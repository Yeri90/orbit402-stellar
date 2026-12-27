import unittest
from orbit402.protocol import X402Challenge, HorizonPaymentVerifier


class TestOrbit402Protocol(unittest.TestCase):
    def setUp(self) -> None:
        self.merchant = "GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7"
        self.issuer = "GBDEVU63Y6NTHJQQZIKVTC23NWLQVP3WJ2RI2OTSJTNYOIGICST6DUXR"
        self.payer = "GBRPYHIL2CI3FNQ4BXLFMNDLFJUNPU2HY3ZMFSHONUCEOASW7QC7OX2H"
        self.challenge = X402Challenge.create(
            resource="/v1/rwa/treasury-yield",
            destination=self.merchant,
            amount="1.25",
            asset_code="ORBITUSD",
            asset_issuer=self.issuer,
            ttl_seconds=600,
        )
        self.verifier = HorizonPaymentVerifier()

    def test_direct_payment_verification_and_replay_block(self) -> None:
        tx_rec = {
            "hash": "a" * 64,
            "successful": True,
            "memo_type": "hash",
            "memo": self.challenge.invoice_hash_b64,
            "source_account": self.payer,
        }
        ops = [
            {
                "type": "payment",
                "from": self.payer,
                "to": self.merchant,
                "asset_type": "credit_alphanum12",
                "asset_code": "ORBITUSD",
                "asset_issuer": self.issuer,
                "amount": "1.2500000",
            }
        ]
        res1 = self.verifier.verify_from_horizon_payloads(self.challenge, tx_rec, ops)
        self.assertTrue(res1.valid)
        self.assertEqual(res1.settlement_mode, "payment")

        # Replay of identical tx hash must be rejected
        res2 = self.verifier.verify_from_horizon_payloads(self.challenge, tx_rec, ops)
        self.assertFalse(res2.valid)
        self.assertIn("Replay", res2.reason)

    def test_sdex_path_payment_verification(self) -> None:
        tx_rec = {
            "hash": "b" * 64,
            "successful": True,
            "memo_type": "hash",
            "memo": self.challenge.invoice_hash_b64,
        }
        ops = [
            {
                "type": "path_payment_strict_receive",
                "from": self.payer,
                "to": self.merchant,
                "asset_type": "credit_alphanum12",
                "asset_code": "ORBITUSD",
                "asset_issuer": self.issuer,
                "amount": "1.2500000",
                "source_asset_type": "native",
                "source_amount": "5.1200000",
            }
        ]
        res = self.verifier.verify_from_horizon_payloads(self.challenge, tx_rec, ops)
        self.assertTrue(res.valid)
        self.assertEqual(res.settlement_mode, "path_payment")

    def test_underpayment_and_memo_mismatch_rejected(self) -> None:
        bad_memo_tx = {
            "hash": "c" * 64,
            "successful": True,
            "memo_type": "hash",
            "memo": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=",
        }
        ops = [
            {
                "type": "payment",
                "from": self.payer,
                "to": self.merchant,
                "asset_code": "ORBITUSD",
                "asset_issuer": self.issuer,
                "amount": "1.2500000",
            }
        ]
        res_memo = self.verifier.verify_from_horizon_payloads(self.challenge, bad_memo_tx, ops)
        self.assertFalse(res_memo.valid)

        underpaid_tx = {
            "hash": "d" * 64,
            "successful": True,
            "memo_type": "hash",
            "memo": self.challenge.invoice_hash_b64,
        }
        underpaid_ops = [{**ops[0], "amount": "1.2400000"}]
        res_amt = self.verifier.verify_from_horizon_payloads(self.challenge, underpaid_tx, underpaid_ops)
        self.assertFalse(res_amt.valid)


if __name__ == "__main__":
    unittest.main()
