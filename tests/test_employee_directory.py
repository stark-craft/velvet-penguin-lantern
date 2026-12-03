import tempfile
import unittest
from pathlib import Path
from openpyxl import Workbook

from news_scrapper.employee_directory import EmployeeDirectory
from news_scrapper.article_sharing import shared_workspace, SHARE_ID


class EmployeeDirectoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.store=EmployeeDirectory(self.root/"employee_directory.db")
        self.path=self.root/"names.xlsx"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self,rows,headers=("Name","ID")):
        workbook=Workbook()
        sheet=workbook.active
        sheet.title="Sheet1"
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        workbook.save(self.path)
        workbook.close()

    def test_import_search_and_duplicate_names(self):
        self.write([("Tony Stark","tony.stark"),("Steve Rogers","steve.rogers"),
                    ("Tony Stark","tony.stark2"),("Tony Stark","TONY.STARK")])
        self.assertEqual(self.store.import_workbook(self.path),{"employees":3,"duplicates_skipped":1})
        self.assertEqual(self.store.search("Stark")[0]["name"],"Tony Stark")
        self.assertEqual(len(self.store.search("Tony Stark")),2)
        self.assertEqual(self.store.search("to sta")[0]["id"],"tony.stark")
        self.assertEqual(self.store.search("STEVE.ROGERS"),[{"name":"Steve Rogers","id":"steve.rogers"}])
        self.assertEqual(self.store.search("s"),[])

    def test_reimport_replaces_cache(self):
        self.write([("Tony Stark","tony.stark")])
        self.store.import_workbook(self.path)
        other=EmployeeDirectory(self.store.path)
        self.assertEqual(len(other.search("tony")),1)
        self.write([("Steve Rogers","steve.rogers")])
        self.store.import_workbook(self.path)
        self.assertEqual(other.search("tony"),[])
        self.assertEqual(other.search("rogers")[0]["id"],"steve.rogers")

    def test_invalid_import_preserves_previous_directory(self):
        self.write([("Tony Stark","tony.stark")])
        self.store.import_workbook(self.path)
        for rows in [
            [("Invalid","tony.stark;steve.rogers")],
            [("Tony Stark","tony.stark"),("Steve Rogers","TONY.STARK")],
            [("Invalid","https://example.com")],
            [],
        ]:
            self.write(rows)
            with self.assertRaises(ValueError):
                self.store.import_workbook(self.path)
            self.assertEqual(len(self.store.search("tony")),1)

    def test_results_are_bounded(self):
        self.write([("Test Employee "+str(i),"test."+str(i)) for i in range(30)])
        self.store.import_workbook(self.path)
        self.assertEqual(len(self.store.search("test",100)),20)

    def test_bad_headers_are_rejected(self):
        self.write([("Tony Stark","tony.stark")],headers=("Full Name","ID"))
        with self.assertRaises(ValueError):
            self.store.import_workbook(self.path)


class SharedArticleTests(unittest.TestCase):
    def test_workspace_and_entitlement(self):
        normal={"title":"Technology news","link":"https://example.com/a"}
        regional={"title":"Regional Samsung news","link":"https://news.samsung.com/fr/a"}
        self.assertEqual(shared_workspace(normal),"all-news")
        self.assertEqual(shared_workspace(regional),"samsung-news")
        self.assertIsNone(shared_workspace({**normal,"globally_removed":True}))
        self.assertIsNone(shared_workspace({**normal,"audiences":["private-team"]}))
        self.assertIsNone(shared_workspace(None))

    def test_share_id_validation(self):
        self.assertTrue(SHARE_ID.fullmatch("a"*32))
        for value in ("a"*31,"g"*32,"../secret","a"*32+"/extra"):
            self.assertIsNone(SHARE_ID.fullmatch(value))


if __name__=="__main__":
    unittest.main()
