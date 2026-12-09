import unittest
from algorithms.disk_scheduling import schedule, compare

class DiskSchedulingTests(unittest.TestCase):
    def test_fcfs_textbook_total(self):
        r = schedule([98,183,37,122,14,124,65,67], 53, 200, algorithm='FCFS')
        self.assertEqual(r['total_movement'], 640)
        self.assertEqual(r['order'], [98,183,37,122,14,124,65,67])

    def test_sstf_order(self):
        r = schedule([98,183,37,122,14,124,65,67], 53, 200, algorithm='SSTF')
        self.assertEqual(r['order'], [65,67,37,14,98,122,124,183])

    def test_scan_and_cscan(self):
        scan = schedule([98,183,37,122,14,124,65,67], 53, 200, 'right', 'SCAN')
        cscan = schedule([98,183,37,122,14,124,65,67], 53, 200, 'right', 'C-SCAN')
        self.assertEqual(scan['path'][-1], 14)
        self.assertIn(199, scan['path'])
        self.assertIn(0, cscan['path'])

    def test_compare_all(self):
        results = compare([10,20,30], 15, 100)
        self.assertEqual(len(results), 6)

    def test_invalid_track(self):
        with self.assertRaises(ValueError):
            schedule([100], 20, 100)

if __name__ == '__main__':
    unittest.main()
