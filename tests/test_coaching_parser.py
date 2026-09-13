from datetime import datetime, timezone
from unittest import TestCase

from playtomic.parsers.coaching import parse_private_class_cards


class CoachingParserTests(TestCase):
    def test_parses_visible_private_class_card(self) -> None:
        xml = """<hierarchy><android.view.View clickable="true"><android.widget.TextView text="Private class"/><android.widget.TextView text="Padel"/><android.widget.TextView text="60, 90 min"/><android.widget.TextView text="Coach"/><android.widget.TextView text="Majed Yousif"/><android.widget.TextView text="Padel Up"/><android.widget.TextView text="25mi · Sterling"/><android.widget.TextView text="From"/><android.widget.TextView text="$175"/></android.view.View></hierarchy>"""
        records = parse_private_class_cards(xml, datetime(2026, 9, 13, tzinfo=timezone.utc))
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].coach, "Majed Yousif")
        self.assertEqual(records[0].venue, "Padel Up")
        self.assertEqual(records[0].duration_minutes, 60)
        self.assertEqual(str(records[0].price), "175")