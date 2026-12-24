import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from app import ai, auth, catalog, db, loans, members, reports
from app.errors import LibraryError, ValidationError


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db.init(Path(self.tmp.name) / "t.db")
        self.now = date(2026, 1, 1)
        loans.today = lambda: self.now
        for i, (t, a, g, d) in enumerate([
                ("Dragon Realm", "A. Smith", "Fantasy", "A young wizard fights a dragon. Magic and swords everywhere. The kingdom is saved."),
                ("Cooking Basics", "B. Jones", "Cooking", "Learn to cook pasta and soups at home. Simple recipes for beginners."),
                ("Space Odyssey", "C. Lee", "Science Fiction", "Astronauts travel to distant planets in a starship.")]):
            catalog.add(t, a, g, 2000 + i, d, 1)
        self.m1 = members.add("Ann", "ann@x.com", "123456", "ann", "secret1")
        self.m2 = members.add("Bob", "bob@x.com")

    def tearDown(self):
        self.tmp.cleanup()

    def test_borrow_return_fine(self):
        loan = loans.borrow(1, self.m1)
        self.assertEqual(loan["due_date"], "2026-01-15")
        with self.assertRaises(LibraryError):
            loans.borrow(1, self.m2)                      # no copies left
        self.now = date(2026, 1, 25)                      # 10 days late
        res = loans.return_book(1)
        self.assertEqual((res["days_late"], res["fine"]), (10, 5.0))
        with self.assertRaises(LibraryError):
            loans.borrow(2, self.m1)                      # unpaid fines block borrowing
        loans.pay_fine(self.m1, 5)
        loans.borrow(2, self.m1)

    def test_partial_payment_and_overpay(self):
        loans.borrow(1, self.m1)
        self.now = date(2026, 1, 17)
        loans.return_book(1)
        self.assertEqual(loans.fines_summary(self.m1)["outstanding"], 1.0)
        with self.assertRaises(LibraryError):
            loans.pay_fine(self.m1, 2)
        loans.pay_fine(self.m1, 0.5)
        self.assertEqual(loans.fines_summary(self.m1)["outstanding"], 0.5)

    def test_renew_rules(self):
        loans.borrow(1, self.m1)
        self.assertEqual(loans.renew(1, self.m1), "2026-01-29")
        loans.renew(1)
        with self.assertRaises(LibraryError):
            loans.renew(1)                                # max 2 renewals

    def test_no_renew_when_reserved_or_overdue(self):
        loans.borrow(1, self.m1)
        loans.reserve(1, self.m2)
        with self.assertRaises(LibraryError):
            loans.renew(1)
        loans.cancel_reservation(1)
        self.now = date(2026, 1, 20)
        with self.assertRaises(LibraryError):
            loans.renew(1)

    def test_reservation_queue(self):
        loans.borrow(1, self.m1)
        loans.reserve(1, self.m2)
        r = loans.reservations(self.m2)[0]
        self.assertFalse(r["ready"])
        loans.return_book(1)
        self.assertTrue(loans.reservations(self.m2)[0]["ready"])
        m3 = members.add("Cy", "cy@x.com")
        with self.assertRaises(LibraryError):
            loans.borrow(1, m3)                           # reserved for Bob
        loans.borrow(1, self.m2)
        self.assertEqual(loans.reservations(), [])

    def test_borrow_limit_and_repeat_detection(self):
        for i in range(5):
            catalog.add(f"Extra {i}", "Z", "X", 2000, "d", 1)
        for b in (1, 2, 3, 4, 5):
            loans.borrow(b, self.m1)
        with self.assertRaises(LibraryError):
            loans.borrow(6, self.m1)
        loans.return_book(1)
        self.assertEqual(len(loans.previous_loans(self.m1, 1)), 1)
        self.assertEqual(len(loans.previous_loans(self.m2, 1)), 0)

    def test_validation_and_auth(self):
        with self.assertRaises(ValidationError):
            members.add("", "bad")
        with self.assertRaises(LibraryError):
            members.add("Dup", "ann@x.com")
        with self.assertRaises(ValidationError):
            catalog.add("T", "A", "G", "abc", "", 1)
        self.assertEqual(auth.authenticate("ann", "secret1")["member_id"], self.m1)
        with self.assertRaises(LibraryError):
            auth.authenticate("ann", "wrong")

    def test_catalog_delete_and_copies(self):
        loans.borrow(1, self.m1)
        with self.assertRaises(ValidationError):
            catalog.update(1, "Dragon Realm", "A. Smith", "Fantasy", 2000, "x", 0)
        with self.assertRaises(LibraryError):
            catalog.delete(1)
        catalog.delete(2)

    def test_ai_search_and_reports(self):
        ai.engine = ai.Engine()
        catalog.ai.engine = ai.engine
        ai.load_embedder = lambda: ai.HashEmbedder()
        ai.engine.load_sync()
        hits, semantic = ai.engine.search("wizard magic dragon")
        self.assertTrue(semantic)
        self.assertEqual(hits[0][0]["title"], "Dragon Realm")
        hits, _ = ai.engine.search("", genre="Cooking")
        self.assertEqual([h[0]["title"] for h in hits], ["Cooking Basics"])
        self.assertIn("Summary:", ai.engine.brief(1))
        loans.borrow(1, self.m1)
        self.assertTrue(ai.engine.recommend(self.m1))
        for name in reports.REPORTS:
            title, headers, rows = reports.run(name)
            reports.export_pdf(title, headers, rows, Path(self.tmp.name) / "r.pdf")
        self.assertEqual(reports.dashboard()["On loan"], 1)


if __name__ == "__main__":
    unittest.main()
