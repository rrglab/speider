from speider import RSSNewsAdapter
feed = """<rss version="2.0"><channel><item><title>Energy update</title><description>Energy demand rises</description><link>https://example.com/article</link></item></channel></rss>"""
a = RSSNewsAdapter({"keywords": ["energy"], "relevance_threshold": 0.3})
records = a._filter_signals(a._parse_feed(feed, "https://example.com/feed"))
assert len(records) == 1
print(records[0].to_dict())
