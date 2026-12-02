import unittest
from datetime import date
from pipeline.data_observatory import check,run,validate_indeed,read_registry
class ObservatoryTests(unittest.TestCase):
    def test_registry(self):
        s=read_registry();self.assertEqual(len(s),14);self.assertEqual(sum(x["kind"]=="manual" for x in s),3)
    def test_calendar(self):
        sources=[{"id":"d","frequency":"daily"},{"id":"w","frequency":"weekly"},{"id":"m","frequency":"monthly"}]
        checker=lambda s:{"id":s["id"],"status":"CHECKED"}
        self.assertEqual(run(sources,True,date(2026,11,24),checker)["due"],1)
        self.assertEqual(run(sources,True,date(2026,11,23),checker)["due"],2)
        self.assertEqual(run(sources,False,date(2026,11,24),checker)["due"],3)
    def test_valid_native(self):
        raw=b"date,jobcountry,variable,indeed_job_postings_index_SA\n2026-01-01,FR,total postings,100\n"
        self.assertEqual(validate_indeed(raw,"indeed_national")["selected_rows"],1)
        with self.assertRaises(ValueError):validate_indeed(raw.replace(b",FR,",b",US,"),"indeed_national")
    def test_fail_closed(self):
        s={"id":"x","kind":"xlsx","url":"https://example.org"}
        r=check(s,lambda *a:(b"<html>blocked</html>","text/html",""))
        self.assertEqual(r["status"],"FAILED");self.assertEqual(r["promotion"],"NOT_PERFORMED")
    def test_manual_no_network(self):
        def fail(*a):raise AssertionError("unexpected call")
        self.assertEqual(check({"id":"x","kind":"manual","reason":"fixture"},fail)["status"],"MANUAL_REVIEW")

class TechnologyMetadataTests(unittest.TestCase):
    def setUp(self):
        import json
        from pipeline.data_observatory import read_technology_candidates,check_technology
        self.json=json
        self.check=check_technology
        self.sources={s["id"]:s for s in read_technology_candidates()}
        self.spec=self.sources["hubego_100k"]
        self.payload={"id":self.spec["repository"],"private":False,"gated":"auto","sha":"a"*40,"lastModified":"2026-11-23T12:00:00Z"}
    def fixture(self,s,p,ctype="application/json",url=None):
        return self.check(s,lambda u,limit:(self.json.dumps(p).encode(),ctype,url or u))
    def test_candidate_registry_separate(self):
        self.assertEqual(len(self.sources),6)
        self.assertFalse(set(self.sources)&{s["id"] for s in read_registry()})
        self.assertEqual(len(read_registry()),14)
    def test_hub_gated_metadata_only(self):
        r=self.fixture(self.spec,self.payload)
        self.assertEqual(r["status"],"UNPINNED_METADATA_REVIEW")
        self.assertEqual(r["metadata"]["gated"],"auto")
        self.assertEqual(r["observation_freshness"],"UNKNOWN")
        self.assertFalse(r["latest_data_verified"])
        self.assertEqual(r["promotion"],"NOT_PERFORMED")
    def test_canonical_pin_and_change(self):
        r=self.fixture(self.spec,self.payload)
        pin={**self.spec,"baseline_metadata_sha256":r["metadata_sha256"]}
        self.assertEqual(self.fixture(pin,{**self.payload,"downloads":99})["status"],"UNCHANGED_VS_PIN")
        self.assertEqual(self.fixture(pin,{**self.payload,"sha":"b"*40})["status"],"CHANGE_REVIEW_REQUIRED")
    def test_identity_rights_and_time(self):
        for p in ({**self.payload,"id":"other/repo"},{**self.payload,"private":True},
                  {**self.payload,"lastModified":"2026-11-23"},{**self.payload,"sha":"bad"},
                  {**self.payload,"gated":None}):
            self.assertEqual(self.fixture(self.spec,p)["status"],"FAILED")
        self.assertEqual(self.fixture({**self.spec,"rights":"OPEN"},self.payload)["status"],"FAILED")
    def test_response_origin_and_mime(self):
        self.assertEqual(self.fixture(self.spec,self.payload,url="https://example.org")["status"],"FAILED")
        self.assertEqual(self.fixture(self.spec,self.payload,ctype="text/html")["status"],"FAILED")
    def test_crossref(self):
        s=self.sources["flynn_energy_paper"]
        p={"status":"ok","message":{"DOI":s["doi"],"deposited":{"date-time":"2026-05-01T10:00:00Z"}}}
        self.assertEqual(self.fixture(s,p)["status"],"UNPINNED_METADATA_REVIEW")
        p["message"]["DOI"]="10.0/other"
        self.assertEqual(self.fixture(s,p)["status"],"FAILED")
    def test_zenodo_no_follow(self):
        s=self.sources["flynn_energy_dataset"]
        p={"id":19180972,"updated":"2026-05-01T10:00:00Z","metadata":{"access_right":"open"},"links":{"latest":"https://zenodo.org/api/records/19180973"}}
        calls=[]
        def fetcher(u,limit):
            calls.append(u)
            return self.json.dumps(p).encode(),"application/json",u
        r=self.check(s,fetcher)
        self.assertEqual(calls,[s["url"]])
        self.assertFalse(r["latest_data_verified"])
        self.assertEqual(r["status"],"UNPINNED_METADATA_REVIEW")
        p["links"]["latest"]="https://example.org/secret"
        self.assertEqual(self.fixture(s,p)["status"],"FAILED")
    def test_network_failure_closed(self):
        def fail(*a):raise OSError("secret")
        r=self.check(self.spec,fail)
        self.assertEqual(r["status"],"FAILED")
        self.assertNotIn("secret",str(r))
