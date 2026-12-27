# Orbit402 — Atomic `x402` Cross-Stablecoin Agent Payments & SLA Escrows on Stellar

**Open-source Python SDK, HTTP 402 (`x402`) Verification Gateway, and Live Stellar Testnet Studio connecting two 2026 Stellar breakthroughs: Agentic `x402` Micropayments and Multi-Stablecoin / RWA Atomic SDEX Settlement.**

- **Live Browser Verification Studio:** https://yeri90.github.io/orbit402-stellar/
- **Network:** Stellar Testnet (`Test SDF Network ; September 2015` — `https://horizon-testnet.stellar.org`)

---

## What It Does & Who It Is For

In 2026, Stellar expanded to **7+ dollar & euro stablecoins** (`USDC`, `EURC`, `PYUSD`, `USDT0`, `USDe`, `MGUSD`, `YLDS`), **$5B+ in tokenized RWAs**, and **`x402` agent payments**. Yet AI agent developers and data/API merchants still face three practical friction points:

1. **Asset Mismatch:** An API merchant prices an endpoint in a specific stablecoin (e.g., `USDC` or `ORBITUSD`), while an autonomous buyer agent only holds native `XLM` (or another dollar token).
2. **Invoice Spoofing & Replay:** Naive payment checks verify that *some* transfer arrived, allowing attackers to replay a single transaction hash across multiple requests or endpoints.
3. **Multi-Step SLA Risk:** Long-running agent tasks need non-custodial escrow with automatic timeout refunds if an agent provider stalls.

**Orbit402** solves all three natively using Stellar Protocol primitives—with **zero custom smart-contract deployment overhead**:

- **Canonical `SHA-256` `MemoHash` Invoice Binding (`X402Challenge` & `HorizonPaymentVerifier`):** Binds `network_passphrase | resource | destination | asset | amount | nonce | expires_at` into a 32-byte `SHA-256` hash attached to the Stellar transaction as `MemoHash`, with strict server-side replay tracking.
- **Cross-Asset Atomic SDEX Settlement (`Orbit402AgentWallet`):** If a buyer agent holds the requested stablecoin, it settles via direct `Payment`. If the agent holds **only native `XLM` (with zero stablecoin balance and no stablecoin trustline)**, it automatically settles the `HTTP 402` invoice in **one atomic `PathPaymentStrictReceive` transaction** routed across Stellar's built-in SDEX orderbook so the merchant receives exact stablecoin finality in ~5 seconds.
- **Time-Bounded Claimable Balance SLA Escrows:** Locks task funds in a native Stellar `CreateClaimableBalance` entry where the provider can claim upon delivery and the buyer agent retains an on-chain relative-time refund predicate (`not(before_relative_time(sla_seconds))`).

---

## Verifiable Stellar Testnet Proof (Transactions & Accounts)

All accounts and transactions below were executed live on Stellar Testnet and can be verified on **Stellar.Expert** or via our live studio (`https://yeri90.github.io/orbit402-stellar/`):

### Testnet Accounts
- **Asset Issuer (`ORBITUSD`):** `GBH2ELOUVXE4Q6WUIMDD5HOYQKLQTGC3SA3XMV6CRKDS3N3JNSMQKHEK`
- **SDEX Market Maker:** `GDU3W7GEFGDODW5MBQ3L3OWFJSTHKTFTHYKHUFUBB3RWHF4TLGMEWHRR`
- **`x402` API Merchant:** `GCA2UTCZJRX6ZUSL5QZZN7ZFZ5JJEC7FTODA6ZYHI6ADCPDXREEZMXWO`
- **Buyer Agent A (Stablecoin Holder):** `GDWA65LCJZF4NHX52BNRYAJW73G323Z35XAIVVPWJ6JVQ67QFVB5FAP6`
- **Buyer Agent B (XLM-Only Wallet):** `GDDEOBDSUEGNSCUN53T3S6SI2RC6A7LFSZ4YLEPJ7BIDBWSSVOSDPFS3`

### Live Transaction Hashes & Claimable Balance ID
| Step | Operation | Transaction Hash / Explorer Link |
|---|---|---|
| 1 | `ChangeTrust` (`ORBITUSD` setup) | [`d623dd781cb6894221dd4ef7589b164a1f835fc259b1834ff4d9516a4de01213`](https://stellar.expert/explorer/testnet/tx/d623dd781cb6894221dd4ef7589b164a1f835fc259b1834ff4d9516a4de01213) |
| 2 | `Payment` (`ORBITUSD` Issuance) | [`9cb099ba0a02381e1061cc512e4568e309a4e205f27818900ebe36b7cb55cc18`](https://stellar.expert/explorer/testnet/tx/9cb099ba0a02381e1061cc512e4568e309a4e205f27818900ebe36b7cb55cc18) |
| 3 | `ManageSellOffer` (`ORBITUSD/XLM` SDEX Liquidity) | [`eeecbc224e5ec6b64689ff48dcfab5bbc6c36a604e7d6c08eaeed0fafc292a4f`](https://stellar.expert/explorer/testnet/tx/eeecbc224e5ec6b64689ff48dcfab5bbc6c36a604e7d6c08eaeed0fafc292a4f) |
| 4 | **`x402` Direct Stablecoin Payment (`1.25 ORBITUSD` + `MemoHash`)** | [`d33f1462c7c70756ac0d946d74bda6735695ccd6fd9fabfbc9426cb789984e2a`](https://stellar.expert/explorer/testnet/tx/d33f1462c7c70756ac0d946d74bda6735695ccd6fd9fabfbc9426cb789984e2a) |
| 5 | **`x402` Cross-Asset Atomic SDEX `PathPaymentStrictReceive` (`XLM -> 2.50 ORBITUSD` + `MemoHash`)** | [`f1af34f458c082171cc9076f9da8e9672f46300ce22dca3669eff7ed8366437f`](https://stellar.expert/explorer/testnet/tx/f1af34f458c082171cc9076f9da8e9672f46300ce22dca3669eff7ed8366437f) |
| 6 | **`CreateClaimableBalance` SLA Escrow (`25.00 ORBITUSD` w/ 1h Refund Predicate)** | [`a565c2ac19ab5fe237dd923292953fbaef26b76000538f4e79390d13138e116b`](https://stellar.expert/explorer/testnet/tx/a565c2ac19ab5fe237dd923292953fbaef26b76000538f4e79390d13138e116b) |

- **On-Chain Claimable Balance ID:** `0000000086825501d2c540e528f8894b3d5228edbc25851fbb51fd986501680740c8a0bf`

---

## How to Run

### Prerequisites
- Python `3.10+`
- Internet access (for live Stellar Testnet Friendbot & Horizon calls; unit tests run 100% offline). No API keys or environment secrets are required.

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Run Offline Protocol Unit Tests
```bash
python -m unittest discover -s tests -v
```

### 3. Start the Full Live Stellar Testnet End-to-End Demo (One Command)
```bash
python scripts/run_testnet_demo.py
```
This single command funds 5 fresh Stellar Testnet accounts via Friendbot, mints `ORBITUSD`, seeds the SDEX orderbook, launches a local `HTTP 402` RWA oracle server, settles two live `x402` challenges (direct stablecoin + XLM-only atomic SDEX path payment), creates a time-locked Claimable Balance SLA escrow, and writes all fresh transaction hashes to `testnet_proof.json`.

### 4. Run the Browser Verification Studio Locally
```bash
python -m http.server 8080
```
Then open `http://localhost:8080` (or visit `https://yeri90.github.io/orbit402-stellar/`).

---

## Current Scope & Honest Limitations
- **Finished & Verified:** Canonical `x402-stellar` challenge builder, `SHA-256` `MemoHash` Horizon transaction verifier (supporting `payment`, `path_payment_strict_send`, and `path_payment_strict_receive`), in-memory replay guard, autonomous agent wallet with automatic `XLM -> Stablecoin` SDEX fallback, time-bounded `CreateClaimableBalance` SLA escrows, unit test suite, and live browser verification studio.
- **Not Yet Implemented (Next Steps for Mainnet):** Persistent Redis/PostgreSQL replay store for multi-worker gateways and Soroban smart-account session-key delegation (`Protocol 29` delegated auth).
