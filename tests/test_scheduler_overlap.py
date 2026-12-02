import threading
import unittest

from news_scrapper.scheduler_runtime import ordered_prefetch


class SchedulerOverlapTests(unittest.TestCase):
    def test_order_and_overlap(self):
        later_started = threading.Event()
        allow_later_finish = threading.Event()

        def fetch(index):
            if index == 1:
                later_started.set()
                if not allow_later_finish.wait(3):
                    raise AssertionError("consumer did not overlap with metadata")
            return index * 10

        with ordered_prefetch(fetch, range(6), 2) as results:
            self.assertEqual(next(results), 0)
            try:
                self.assertTrue(later_started.wait(2))
                self.assertFalse(allow_later_finish.is_set())
            finally:
                allow_later_finish.set()
            self.assertEqual(list(results), [10, 20, 30, 40, 50])

    def test_bounded_submission(self):
        consumed = []

        def source():
            for i in range(100):
                consumed.append(i)
                yield i

        with ordered_prefetch(lambda i: i, source(), 3) as results:
            self.assertEqual(len(consumed), 6)
            self.assertEqual(next(results), 0)
            self.assertEqual(len(consumed), 7)

    def test_serial_and_empty(self):
        with ordered_prefetch(lambda i: i + 1, [1, 2], 1) as results:
            self.assertEqual(list(results), [2, 3])
        with ordered_prefetch(lambda i: i, [], 3) as results:
            self.assertEqual(list(results), [])

    def test_worker_error_propagates(self):
        def fetch(index):
            if index == 1:
                raise ValueError("failed")
            return index

        with self.assertRaisesRegex(ValueError, "failed"):
            with ordered_prefetch(fetch, range(3), 2) as results:
                list(results)


if __name__ == "__main__":
    unittest.main()
