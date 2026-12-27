from __future__ import annotations

import base64
import hashlib
import secrets
import time
import urllib.request
import json
from dataclasses import dataclass
from decimal import Decimal
from typing import Dict, Optional, Set, Tuple

from stellar_sdk import (
    Asset,
    Claimant,
    ClaimPredicate,
    Keypair,
    Network,
    Server,
    TransactionBuilder,
)


@dataclass(frozen=True)
class X402Challenge:
    """Represents an HTTP 402 (x402) Stellar payment challenge."""

    resource: str
    destination: str
    asset_code: str
    asset_issuer: Optional[str]  # None if native XLM
    amount: str
    nonce: str
    expires_at: int
    network_passphrase: str = Network.TESTNET_NETWORK_PASSPHRASE

    @classmethod
    def create(
        cls,
        resource: str,
        destination: str,
        amount: str,
        asset_code: str = "XLM",
        asset_issuer: Optional[str] = None,
        ttl_seconds: int = 300,
        network_passphrase: str = Network.TESTNET_NETWORK_PASSPHRASE,
    ) -> "X402Challenge":
        return cls(
            resource=resource,
            destination=destination,
            asset_code=asset_code,
            asset_issuer=asset_issuer,
            amount=str(Decimal(amount)),
            nonce=secrets.token_hex(12),
            expires_at=int(time.time()) + ttl_seconds,
            network_passphrase=network_passphrase,
        )

    @property
    def asset_identifier(self) -> str:
        if self.asset_code == "XLM" or not self.asset_issuer:
            return "native"
        return f"{self.asset_code}:{self.asset_issuer}"

    @property
    def invoice_hash_bytes(self) -> bytes:
        canonical = (
            f"orbit402|v1|{self.network_passphrase}|{self.resource}|"
            f"{self.destination}|{self.asset_identifier}|{self.amount}|"
            f"{self.nonce}|{self.expires_at}"
        )
        return hashlib.sha256(canonical.encode("utf-8")).digest()

    @property
    def invoice_hash_hex(self) -> str:
        return self.invoice_hash_bytes.hex()

    @property
    def invoice_hash_b64(self) -> str:
        return base64.b64encode(self.invoice_hash_bytes).decode("ascii")

    def to_www_authenticate_header(self) -> str:
        return (
            f'x402-stellar network="{self.network_passphrase}", '
            f'destination="{self.destination}", '
            f'asset="{self.asset_identifier}", '
            f'amount="{self.amount}", '
            f'nonce="{self.nonce}", '
            f'expires_at="{self.expires_at}", '
            f'memo_hash_hex="{self.invoice_hash_hex}"'
        )

    def to_dict(self) -> Dict[str, object]:
        return {
            "scheme": "x402-stellar",
            "resource": self.resource,
            "destination": self.destination,
            "asset": self.asset_identifier,
            "asset_code": self.asset_code,
            "asset_issuer": self.asset_issuer,
            "amount": self.amount,
            "nonce": self.nonce,
            "expires_at": self.expires_at,
            "network_passphrase": self.network_passphrase,
            "memo_hash_hex": self.invoice_hash_hex,
            "memo_hash_b64": self.invoice_hash_b64,
        }


@dataclass
class VerificationResult:
    valid: bool
    reason: str
    tx_hash: str
    settled_amount: Optional[str] = None
    settlement_mode: Optional[str] = None  # "payment" or "path_payment"
    payer: Optional[str] = None


class HorizonPaymentVerifier:
    """Verifies on-chain Stellar x402 settlements with replay and memo-hash enforcement."""

    def __init__(self, horizon_url: str = "https://horizon-testnet.stellar.org") -> None:
        self.horizon_url = horizon_url.rstrip("/")
        self._spent_tx_hashes: Set[str] = set()

    def verify_from_horizon_payloads(
        self,
        challenge: X402Challenge,
        tx_record: Dict[str, object],
        ops_records: list[Dict[str, object]],
        now_ts: Optional[int] = None,
    ) -> VerificationResult:
        tx_hash = str(tx_record.get("hash", ""))
        now = int(time.time()) if now_ts is None else now_ts

        if now > challenge.expires_at:
            return VerificationResult(False, "Challenge expired", tx_hash)

        if not tx_hash or tx_hash in self._spent_tx_hashes:
            return VerificationResult(False, "Replay detected or empty tx hash", tx_hash)

        if not tx_record.get("successful", False):
            return VerificationResult(False, "Transaction failed on ledger", tx_hash)

        if tx_record.get("memo_type") != "hash":
            return VerificationResult(False, "Transaction missing MemoHash invoice binding", tx_hash)

        if tx_record.get("memo") != challenge.invoice_hash_b64:
            return VerificationResult(False, "MemoHash mismatch against x402 invoice", tx_hash)

        req_amt = Decimal(challenge.amount)
        is_native = challenge.asset_identifier == "native"

        for op in ops_records:
            op_type = op.get("type")
            if op_type not in (
                "payment",
                "path_payment_strict_send",
                "path_payment_strict_receive",
            ):
                continue

            if op.get("to") != challenge.destination:
                continue

            if is_native:
                if op.get("asset_type") != "native":
                    continue
            else:
                if (
                    op.get("asset_code") != challenge.asset_code
                    or op.get("asset_issuer") != challenge.asset_issuer
                ):
                    continue

            paid = Decimal(str(op.get("amount", "0")))
            if paid >= req_amt:
                self._spent_tx_hashes.add(tx_hash)
                mode = "payment" if op_type == "payment" else "path_payment"
                payer = str(op.get("from") or tx_record.get("source_account") or "")
                return VerificationResult(
                    valid=True,
                    reason="Verified on-chain settlement",
                    tx_hash=tx_hash,
                    settled_amount=str(paid),
                    settlement_mode=mode,
                    payer=payer,
                )

        return VerificationResult(
            False,
            "No matching payment or path_payment operation satisfied asset/amount/destination",
            tx_hash,
        )

    def verify_live_tx(self, challenge: X402Challenge, tx_hash: str) -> VerificationResult:
        tx_url = f"{self.horizon_url}/transactions/{tx_hash}"
        ops_url = f"{self.horizon_url}/transactions/{tx_hash}/operations?limit=50"
        req1 = urllib.request.Request(tx_url, headers={"Accept": "application/json"})
        req2 = urllib.request.Request(ops_url, headers={"Accept": "application/json"})
        with urllib.request.urlopen(req1, timeout=12) as r1:
            tx_rec = json.loads(r1.read().decode("utf-8"))
        with urllib.request.urlopen(req2, timeout=12) as r2:
            ops_rec = json.loads(r2.read().decode("utf-8")).get("_embedded", {}).get("records", [])
        return self.verify_from_horizon_payloads(challenge, tx_rec, ops_rec)


class Orbit402AgentWallet:
    """Autonomous Stellar wallet for paying x402 invoices (direct or cross-asset SDEX path) and SLA escrows."""

    def __init__(
        self,
        keypair: Keypair,
        horizon_url: str = "https://horizon-testnet.stellar.org",
        network_passphrase: str = Network.TESTNET_NETWORK_PASSPHRASE,
        base_fee: int = 1000,
    ) -> None:
        self.keypair = keypair
        self.server = Server(horizon_url=horizon_url)
        self.network_passphrase = network_passphrase
        self.base_fee = base_fee

    @property
    def public_key(self) -> str:
        return self.keypair.public_key

    def _to_sdk_asset(self, code: str, issuer: Optional[str]) -> Asset:
        if code == "XLM" or not issuer:
            return Asset.native()
        return Asset(code, issuer)

    def get_balance(self, asset_code: str = "XLM", asset_issuer: Optional[str] = None) -> Decimal:
        acct = self.server.accounts().account_id(self.public_key).call()
        for b in acct.get("balances", []):
            if asset_code == "XLM" or not asset_issuer:
                if b.get("asset_type") == "native":
                    return Decimal(b["balance"])
            else:
                if b.get("asset_code") == asset_code and b.get("asset_issuer") == asset_issuer:
                    return Decimal(b["balance"])
        return Decimal("0")

    def pay_x402_challenge(
        self,
        challenge: X402Challenge,
        force_path_from_xlm: bool = False,
        max_xlm_spend: str = "25.0000000",
    ) -> Tuple[str, str]:
        """
        Pays an X402Challenge on Stellar.
        Automatically uses direct Payment if holding enough target asset, or atomic SDEX
        PathPaymentStrictReceive from native XLM if `force_path_from_xlm=True` or balance is insufficient.
        Returns `(tx_hash, mode)`.
        """
        dest_asset = self._to_sdk_asset(challenge.asset_code, challenge.asset_issuer)
        needed = Decimal(challenge.amount)
        held = self.get_balance(challenge.asset_code, challenge.asset_issuer)
        source_acct = self.server.load_account(self.public_key)

        builder = TransactionBuilder(
            source_account=source_acct,
            network_passphrase=self.network_passphrase,
            base_fee=self.base_fee,
        ).add_hash_memo(challenge.invoice_hash_bytes)

        if not force_path_from_xlm and held >= needed:
            mode = "direct_payment"
            builder.append_payment_op(
                destination=challenge.destination,
                asset=dest_asset,
                amount=challenge.amount,
            )
        else:
            mode = "sdex_path_payment_from_xlm"
            builder.append_path_payment_strict_receive_op(
                 destination=challenge.destination,
                send_asset=Asset.native(),
                send_max=max_xlm_spend,
                dest_asset=dest_asset,
                dest_amount=challenge.amount,
                path=[],
            )

        tx = builder.set_timeout(120).build()
        tx.sign(self.keypair)
        resp = self.server.submit_transaction(tx)
        return str(resp["hash"]), mode

    def create_sla_escrow(
        self,
        provider_public_key: str,
        amount: str,
        asset_code: str = "XLM",
        asset_issuer: Optional[str] = None,
        refund_after_seconds: int = 3600,
        job_reference: str = "orbit402-sla",
    ) -> Tuple[str, Optional[str]]:
        """
        Locks funds in a Stellar Protocol Claimable Balance SLA Escrow:
        - Provider can claim immediately upon completing the SLA task.
        - Buyer Agent retains an on-chain time-locked clawback/refund predicate after `refund_after_seconds`.
        Returns `(tx_hash, balance_id)`.
        """
        asset = self._to_sdk_asset(asset_code, asset_issuer)
        provider_claimant = Claimant(
            destination=provider_public_key,
            predicate=ClaimPredicate.predicate_unconditional(),
        )
        # Buyer refund unlocks ONLY AFTER `refund_after_seconds` has elapsed
        buyer_refund_predicate = ClaimPredicate.predicate_not(
            ClaimPredicate.predicate_before_relative_time(refund_after_seconds)
        )
        buyer_claimant = Claimant(
            destination=self.public_key,
            predicate=buyer_refund_predicate,
        )

        source_acct = self.server.load_account(self.public_key)
        tx = (
            TransactionBuilder(
                source_account=source_acct,
                network_passphrase=self.network_passphrase,
                base_fee=self.base_fee,
            )
            .add_text_memo(job_reference[:28])
            .append_create_claimable_balance_op(
                asset=asset,
                amount=str(Decimal(amount)),
                claimants=[provider_claimant, buyer_claimant],
            )
            .set_timeout(120)
            .build()
        )
        tx.sign(self.keypair)
        resp = self.server.submit_transaction(tx)
        tx_hash = str(resp["hash"])

        # Query claimable balances sponsored by this account to grab the exact on-chain balance ID
        cb_records = (
            self.server.claimable_balances()
            .for_sponsor(self.public_key)
            .order(desc=True)
            .limit(5)
            .call()
            .get("_embedded", {})
            .get("records", [])
        )
        bal_id = cb_records[0]["id"] if cb_records else None
        return tx_hash, bal_id
