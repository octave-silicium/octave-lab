import copy
import unittest
from pipeline.economic_postlab_governance import ROOT, MAIN, DETAIL, LEDGER, read, validate, template, validate_receipt, historical_coverage, verify_changed_receipts

class TestPostlabGovernance(unittest.TestCase):
    def setUp(self):
        self.main=read(ROOT/MAIN)
        self.detail=read(ROOT/DETAIL)
        self.ledger=read(ROOT/LEDGER)
    def test_inventory(self):
        self.assertEqual(validate(self.main,self.detail,self.ledger)["items"],383)
    def test_gap_omission(self):
        self.ledger['entries']=[e for e in self.ledger['entries'] if e['id']!='GAP02-PH01']
        with self.assertRaisesRegex(ValueError,'MISSING_OR_UNKNOWN'):
            validate(self.main,self.detail,self.ledger)
    def test_missing(self):
        self.ledger["entries"].pop()
        with self.assertRaisesRegex(ValueError,"MISSING_OR_UNKNOWN"):
            validate(self.main,self.detail,self.ledger)
    def test_unproven_closure(self):
        self.ledger["entries"][0]["status"]="COMPLETE"
        with self.assertRaisesRegex(ValueError,"UNPROVEN_CLOSURE"):
            validate(self.main,self.detail,self.ledger)
    def test_unproven_step(self):
        next(iter(self.ledger["entries"][0]["steps"].values()))["status"]="DONE"
        with self.assertRaisesRegex(ValueError,"UNPROVEN_DONE"):
            validate(self.main,self.detail,self.ledger)
    def test_unreviewed_template(self):
        r=template(self.ledger,"V3e")
        self.assertEqual(len(r["dispositions"]),383)
        with self.assertRaises(ValueError):
            validate_receipt(self.ledger,r)
    def test_receipt_complete_and_missing(self):
        r=template(self.ledger,"fixture")
        r.update(status="REVIEWED",date="fixture",reviewer="fixture",scope="fixture",baseline_commit="fixture",next_milestone="fixture")
        for d in r["dispositions"]:
            d.update(status="OUT_OF_SCOPE",reason="synthetic test only",next_action="review at next scope")
        self.assertEqual(validate_receipt(self.ledger,r)["dispositions"],383)
        r["dispositions"].pop()
        with self.assertRaisesRegex(ValueError,"RECEIPT_COVERAGE"):
            validate_receipt(self.ledger,r)
    def test_changed_label(self):
        self.ledger["entries"][0]["label"]="changed"
        with self.assertRaisesRegex(ValueError,"LABEL_OR_KIND_CHANGED"):
            validate(self.main,self.detail,self.ledger)

    def test_historical_omission(self):
        previous=copy.deepcopy(self.ledger)
        self.ledger['entries'].pop()
        with self.assertRaisesRegex(ValueError,'HISTORICAL_OMISSION'):
            historical_coverage(previous,self.ledger)
    def test_historical_step_omission(self):
        previous=copy.deepcopy(self.ledger)
        self.ledger['entries'][0]['steps'].pop(next(iter(self.ledger['entries'][0]['steps'])))
        with self.assertRaisesRegex(ValueError,'HISTORICAL_STEP_OMISSION'):
            historical_coverage(previous,self.ledger)
    def test_roadmap_receipt_required(self):
        with self.assertRaisesRegex(ValueError,'ROADMAP_WITHOUT_POSTLAB_RECEIPT'):
            verify_changed_receipts(self.ledger,['docs/ROADMAP.md'])
        self.assertFalse(verify_changed_receipts(self.ledger,['audits/latest_multisource.json'])['roadmap_changed'])
