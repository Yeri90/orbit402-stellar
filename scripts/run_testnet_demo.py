from __future__ import annotations

import json
import os
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Dict

# Allow running directly from repo root: `python scripts/run_testnet_demo.py`
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder
from orbit402.protocol import HorizonPaymentVerifier, Orbit402AgentWallet, X402Challenge

HORIZON_URL = "https://horizon-testnet.stellar.org"
FRIENDBOT_URL = "https://friendbot.stellar.org"
PASSPHRASE = Network.TESTNET_NETWORK_PASSPHRASE


def fund_testnet_account(public_key: str) -> str:
    url = f"{FRIENDBOT_URL}?addr={public_key}"
    req = urllib.request.Request(url, headers={"User-Agent": "Orbit402-Stellar-SDK/0.1"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return str(data.get("hash", ""))


class LocalX402GatewayHandler(BaseHTTPRequestHandler):
    """Minimal real HTTP 402 (x402) gateway verifying Stellar Horizon settlements live."""

    challenges: Dict[str, X402Challenge] = {}
    verifier = HorizonPaymentVerifier(horizon_url=HORIZON_URL)
    merchant_pubkey: str = ""
    asset_code: str = "ORBITUSD"
    asset_issuer: str = ""

    def log_message(self, format: str, *args: object) -> None:
        return  # Keep CLI output clean

    def do_GET(self) -> None:
        tx_hash = self.headers.get("X-Payment-Tx", "").strip()
        nonce = self.headers.get("X-Payment-Nonce", "").strip()
        price = "1.25" if "treasury" in self.path else "2.50"

        if not tx_hash or not nonce or nonce not in self.challenges:
            challenge = X402Challenge.create(
                resource=self.path,
                destination=self.merchant_pubkey,
                amount=price,
                asset_code=self.asset_code,
                asset_issuer=self.asset_issuer,
            )
            self.challenges[challenge.nonce] = challenge
            body = json.dumps({"error": "payment_required", "x402": challenge.to_dict()}).encode("utf-8")
            self.send_response(402)
            self.send_header("Content-Type", "application/json")
            self.send_header("WWW-Authenticate", challenge.to_www_authenticate_header())
            self.end_headers()
            self.wfile.write(body)
            return

        challenge = self.challenges[nonce]
        result = self.verifier.verify_live_tx(challenge, tx_hash)
        if not result.valid:
            body = json.dumps({"error": "payment_invalid", "reason": result.reason}).encode("utf-8")
            self.send_response(402)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return

        payload = {
            "status": "unlocked",
            "resource": self.path,
            "settlement": {
                "tx_hash": result.tx_hash,
                "mode": result.settlement_mode,
                "settled_amount": f"{result.settled_amount} {self.asset_code}",
                "payer": result.payer,
            },
            "data": {
                "instrument": "Stellar Tokenized US Treasury Basket (2026 Mixtape RWA)",
                "apy_pct": 4.87,
                "oracle_sources": ["Reflector", "Pyth", "RedStone"],
            },
        }
        body = json.dumps(payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)


def agent_fetch_with_x402(url: str, wallet: Orbit402AgentWallet, force_path_xlm: bool = False) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        if err.code != 402:
            raise
        challenge_body = json.loads(err.read().decode("utf-8"))["x402"]
        challenge = X402Challenge(
            resource=challenge_body["resource"],
            destination=challenge_body["destination"],
            asset_code=challenge_body["asset_code"],
            asset_issuer=challenge_body["asset_issuer"],
            amount=challenge_body["amount"],
            nonce=challenge_body["nonce"],
            expires_at=int(challenge_body["expires_at"]),
            network_passphrase=challenge_body["network_passphrase"],
        )
        tx_hash, mode = wallet.pay_x402_challenge(challenge, force_path_from_xlm=force_path_xlm)
        print(f"  -> Paid HTTP 402 challenge ({challenge.amount} {challenge.asset_code}) via [{mode}]")
        print(f"     Stellar Testnet Tx: https://stellar.expert/explorer/testnet/tx/{tx_hash}")

        retry_req = urllib.request.Request(
            url,
            headers={
                "X-Payment-Tx": tx_hash,
                "X-Payment-Nonce": challenge.nonce,
            },
        )
        with urllib.request.urlopen(retry_req, timeout=15) as resp2:
            return json.loads(resp2.read().decode("utf-8"))


def main() -> None:
    server = Server(horizon_url=HORIZON_URL)
    issuer_kp = Keypair.random()
    lp_kp = Keypair.random()
    merchant_kp = Keypair.random()
    agent_stable_kp = Keypair.random()
    agent_xlm_only_kp = Keypair.random()

    print("=== Orbit402 Live Stellar Testnet End-to-End Execution ===")
    for label, kp in [
        ("Issuer (ORBITUSD)", issuer_kp),
        ("SDEX Market Maker", lp_kp),
        ("x402 API Merchant", merchant_kp),
        ("Buyer Agent A (Stablecoin)", agent_stable_kp),
        ("Buyer Agent B (XLM-Only)", agent_xlm_only_kp),
    ]:
        fund_testnet_account(kp.public_key)
        print(f"  [Funded] {label:<28} {kp.public_key}")

    orbit_usd = Asset("ORBITUSD", issuer_kp.public_key)

    # 1. Establish ORBITUSD trustlines for LP, Merchant, and Agent A
    trust_txs = []
    for kp in (lp_kp, merchant_kp, agent_stable_kp):
        acct = server.load_account(kp.public_key)
        tx = (
            TransactionBuilder(acct, PASSPHRASE, base_fee=1000)
            .append_change_trust_op(asset=orbit_usd, limit="500000")
            .set_timeout(120)
            .build()
        )
        tx.sign(kp)
        r = server.submit_transaction(tx)
        trust_txs.append(r["hash"])
    print(f"\n[1/5] Trustlines established for ORBITUSD (Tx: {trust_txs[0]})")

    # 2. Mint ORBITUSD to LP (5,000) and Agent A (100)
    issuer_acct = server.load_account(issuer_kp.public_key)
    mint_tx = (
        TransactionBuilder(issuer_acct, PASSPHRASE, base_fee=1000)
        .append_payment_op(destination=lp_kp.public_key, asset=orbit_usd, amount="5000.00")
        .append_payment_op(destination=agent_stable_kp.public_key, asset=orbit_usd, amount="100.00")
        .set_timeout(120)
        .build()
    )
    mint_tx.sign(issuer_kp)
    mint_resp = server.submit_transaction(mint_tx)
    print(f"[2/5] Minted ORBITUSD to LP & Agent A: https://stellar.expert/explorer/testnet/tx/{mint_resp['hash']}")

    # 3. Post SDEX orderbook liquidity offer: Sell 2,000 ORBITUSD for XLM (price = 2.5 XLM per ORBITUSD)
    lp_acct = server.load_account(lp_kp.public_key)
    dex_tx = (
        TransactionBuilder(lp_acct, PASSPHRASE, base_fee=1000)
        .append_manage_sell_offer_op(
            selling=orbit_usd,
            buying=Asset.native(),
            amount="2000.00",
            price="2.5",
        )
        .set_timeout(120)
        .build()
    )
    dex_tx.sign(lp_kp)
    dex_resp = server.submit_transaction(dex_tx)
    print(f"[3/5] Seeded Stellar SDEX Orderbook (ORBITUSD/XLM): https://stellar.expert/explorer/testnet/tx/{dex_resp['hash']}")

    # Start local HTTP 402 server
    LocalX402GatewayHandler.merchant_pubkey = merchant_kp.public_key
    LocalX402GatewayHandler.asset_issuer = issuer_kp.public_key
    httpd = HTTPServer(("127.0.0.1", 0), LocalX402GatewayHandler)
    port = httpd.server_port
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()

    try:
        # 4A. Agent A settles HTTP 402 challenge directly in ORBITUSD
        print("\n[4A/5] Agent A calling x402 API (Direct ORBITUSD Stablecoin Settlement)...")
        wallet_a = Orbit402AgentWallet(agent_stable_kp, horizon_url=HORIZON_URL)
        res_a = agent_fetch_with_x402(f"http://127.0.0.1:{port}/v1/rwa/treasury-yield", wallet_a)
        print(f"     Unlocked HTTP 200 payload: APY={res_a['data']['apy_pct']}% | Mode={res_a['settlement']['mode']}")

        # 4B. Agent B holds ONLY native XLM (0 ORBITUSD, no ORBITUSD trustline!) and settles an ORBITUSD x402 invoice via atomic SDEX PathPayment!
        print("\n[4B/5] Agent B (XLM-only wallet, 0 ORBITUSD) calling x402 API via Atomic SDEX PathPayment...")
        wallet_b = Orbit402AgentWallet(agent_xlm_only_kp, horizon_url=HORIZON_URL)
        res_b = agent_fetch_with_x402(
            f"http://127.0.0.1:{port}/v1/rwa/cross-asset-quote",
            wallet_b,
            force_path_xlm=True,
        )
        print(f"     Unlocked HTTP 200 payload: Mode={res_b['settlement']['mode']} | Settled={res_b['settlement']['settled_amount']}")

        # 5. Create Time-Bounded Claimable Balance SLA Escrow on Stellar Testnet
        print("\n[5/5] Locking 25.00 ORBITUSD in Time-Bounded Claimable Balance SLA Escrow...")
        escrow_tx_hash, balance_id = wallet_a.create_sla_escrow(
            provider_public_key=merchant_kp.public_key,
            amount="25.00",
            asset_code="ORBITUSD",
            asset_issuer=issuer_kp.public_key,
            refund_after_seconds=3600,
            job_reference="orbit402-sla-job-01",
        )
        print(f"     Escrow Tx: https://stellar.expert/explorer/testnet/tx/{escrow_tx_hash}")
        print(f"     On-Chain Claimable Balance ID: {balance_id}")
    finally:
        httpd.shutdown()

    proof = {
        "network": PASSPHRASE,
        "horizon_url": HORIZON_URL,
        "accounts": {
            "issuer": issuer_kp.public_key,
            "sdex_market_maker": lp_kp.public_key,
            "x402_merchant": merchant_kp.public_key,
            "buyer_agent_stablecoin": agent_stable_kp.public_key,
            "buyer_agent_xlm_only": agent_xlm_only_kp.public_key,
        },
        "asset": f"ORBITUSD:{issuer_kp.public_key}",
        "transactions": {
            "trustline_setup": trust_txs,
            "stablecoin_mint": mint_resp["hash"],
            "sdex_liquidity_offer": dex_resp["hash"],
            "x402_direct_stablecoin_payment": res_a["settlement"]["tx_hash"],
            "x402_atomic_xlm_to_stablecoin_path_payment": res_b["settlement"]["tx_hash"],
            "sla_claimable_balance_escrow": escrow_tx_hash,
        },
        "claimable_balance_id": balance_id,
    }
    proof_path = os.path.join(ROOT_DIR, "testnet_proof.json")
    with open(proof_path, "w", encoding="utf-8") as f:
        json.dump(proof, f, indent=2)
    print(f"\nSaved verifiable on-chain proof to: {proof_path}")


if __name__ == "__main__":
    main()
