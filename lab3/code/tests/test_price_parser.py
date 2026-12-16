"""REQ-014：独立测试价格的元/分转换，不访问数据库。"""

import unittest

from secondhand.repository.timeutil import format_price, parse_price_cents


class PriceParserTest(unittest.TestCase):
    """空值是查询的缺省标记，保存草稿时由业务层拒绝。"""

    def test_blank_is_unspecified(self):
        self.assertEqual(parse_price_cents("  "), 0)

    def test_one_cent(self):
        self.assertEqual(parse_price_cents("0.01"), 1)

    def test_whole_yuan(self):
        self.assertEqual(parse_price_cents("7"), 700)

    def test_tenths_are_scaled(self):
        self.assertEqual(parse_price_cents("2.3"), 230)

    def test_leading_zeroes_and_outer_spaces(self):
        self.assertEqual(parse_price_cents(" 001.05 "), 105)

    def test_upper_bound_round_trip(self):
        cents = 2**63 - 1
        self.assertEqual(parse_price_cents(format_price(cents)), cents)

    def test_reject_first_value_above_storage_limit(self):
        with self.assertRaises(ValueError):
            parse_price_cents("92233720368547758.08")

    def test_reject_negative_fraction(self):
        with self.assertRaises(ValueError):
            parse_price_cents("-0.01")

    def test_reject_negative_whole(self):
        with self.assertRaises(ValueError):
            parse_price_cents("-1")

    def test_reject_zero(self):
        with self.assertRaises(ValueError):
            parse_price_cents("0.00")

    def test_reject_excess_precision(self):
        with self.assertRaises(ValueError):
            parse_price_cents("1.001")

    def test_reject_extra_separator(self):
        with self.assertRaises(ValueError):
            parse_price_cents("1.2.3")

    def test_reject_non_numeric_integer(self):
        with self.assertRaises(ValueError):
            parse_price_cents("one.00")

    def test_reject_missing_fraction(self):
        with self.assertRaises(ValueError):
            parse_price_cents("1.")

    def test_reject_non_numeric_fraction(self):
        with self.assertRaises(ValueError):
            parse_price_cents("1.a")
