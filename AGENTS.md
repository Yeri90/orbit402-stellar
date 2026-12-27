# AGENTS.md — Automated Judge & Agent Execution Guide

## Project Summary
`Orbit402` implements HTTP 402 (`x402-stellar`) micropayments with `SHA-256` `MemoHash` invoice binding, automatic `XLM -> Stablecoin` SDEX `PathPaymentStrictReceive` fallback, and time-bounded `CreateClaimableBalance` SLA escrows on Stellar Testnet.

## Environment & Secrets
- **Required Environment Variables:** None (`0` secrets required).
- **Default Network:** `https://horizon-testnet.stellar.org` (`Test SDF Network ; September 2015`).

## One-Command Verification

1. **Install dependency:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Run offline deterministic unit tests:**
   ```bash
   python -m unittest discover -s tests -v
   ```
3. **Run live end-to-end Stellar Testnet demo (creates fresh funded Testnet wallets, local x402 HTTP server, SDEX offer, direct + cross-asset x402 settlements, and Claimable Balance escrow):**
   ```bash
   python scripts/run_testnet_demo.py
   ```

## File Map
- `orbit402/protocol.py` — Core `X402Challenge`, `HorizonPaymentVerifier`, and `Orbit402AgentWallet`.
- `scripts/run_testnet_demo.py` — Live local HTTP 402 server + Stellar Testnet end-to-end runner producing `testnet_proof.json`.
- `tests/test_protocol.py` — Offline `unittest` suite covering direct payments, SDEX path payments, replay blocking, memo mismatch, and underpayment rejection.
- `index.html` — Zero-build browser verification studio querying Horizon Testnet live (`https://yeri90.github.io/orbit402-stellar/`).
- `testnet_proof.json` — Recorded Stellar Testnet accounts, 6 transaction hashes, and Claimable Balance ID.
