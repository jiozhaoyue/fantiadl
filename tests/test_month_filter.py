import unittest

from fantiadl.models import FantiaClub, FantiaDownloader


class FakeResponse:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass


def post_card(post_id, card_date):
    return (
        '<div class="post">'
        f'<a class="link-block" href="/posts/{post_id}"></a>'
        '<div class="post-date">'
        f'<span class="mr-5">{card_date}</span>'
        '</div>'
        '</div>'
    )


def post_page(*cards):
    return "".join(cards)


class FakeCrawlDb:
    def __init__(self, state=None, matched_post_ids=None, cached_metadata=None):
        self.conn = True
        self.state = state
        self.matched_post_ids = matched_post_ids or []
        self.cached_metadata = cached_metadata or {}
        self.saved_states = []
        self.saved_metadata = []

    def find_crawl_state(self, crawl_key):
        return self.state

    def get_crawl_matched_post_ids(self, crawl_key):
        return list(self.matched_post_ids)

    def update_crawl_state(self, crawl_key, fanclub_id, next_page, completed=0):
        self.saved_states.append((crawl_key, str(fanclub_id), next_page, completed))
        self.state = {"crawl_key": crawl_key, "fanclub": str(fanclub_id), "next_page": next_page, "completed": completed}

    def find_crawl_post_metadata(self, crawl_key, post_id):
        return self.cached_metadata.get(str(post_id))

    def insert_crawl_post_metadata(self, crawl_key, post_id, page_number, post_index, posted_at, converted_at, matched_month, error=None):
        record = {
            "crawl_key": crawl_key,
            "post_id": str(post_id),
            "page_number": page_number,
            "post_index": post_index,
            "posted_at": posted_at,
            "converted_at": converted_at,
            "matched_month": matched_month,
            "error": error,
        }
        self.saved_metadata.append(record)
        self.cached_metadata[str(post_id)] = record
        if matched_month:
            self.matched_post_ids.append(str(post_id))


class FetchFanclubPostsMonthFilterTests(unittest.TestCase):
    def make_downloader(self, pages, post_dates, month_limits, db=None):
        downloader = FantiaDownloader.__new__(FantiaDownloader)
        downloader.month_limits = month_limits
        downloader.continue_on_error = False
        downloader.output = lambda output: None
        downloader.db = db or type("NoDb", (), {"conn": None})()
        downloader.requested_pages = []

        def robust_request(method, url, **kwargs):
            page_number = int(url.rsplit("=", 1)[1])
            downloader.requested_pages.append(page_number)
            return FakeResponse(pages.get(page_number, ""))

        downloader._robust_request = robust_request
        downloader.fetch_post_metadata = lambda post_id, **kwargs: {"posted_at": post_dates[str(post_id)]}
        return downloader

    def test_month_filter_uses_posted_at_not_card_update_date(self):
        pages = {
            1: post_page(
                post_card("10", "2022-02-01 10:00"),
                post_card("11", "2021-12-31 05:31"),
            ),
            2: post_page(post_card("12", "2021-12-15 10:00")),
            3: post_page(post_card("13", "2021-11-30 10:00")),
        }
        post_dates = {
            "10": "Fri, 10 Dec 2021 22:38:36 +0900",
            "11": "Fri, 10 Sep 2021 22:38:36 +0900",
            "12": "Wed, 15 Dec 2021 10:00:00 +0900",
            "13": "Tue, 30 Nov 2021 10:00:00 +0900",
        }
        downloader = self.make_downloader(pages, post_dates, [(2021, 12)])

        post_ids = downloader.fetch_fanclub_posts(FantiaClub("78613"))

        self.assertEqual(["10", "12"], post_ids)

    def test_without_month_filter_does_not_fetch_post_metadata(self):
        pages = {
            1: post_page(post_card("10", "2022-02-01 10:00")),
            2: post_page(post_card("11", "2021-12-31 05:31")),
        }
        downloader = self.make_downloader(pages, {}, [])
        downloader.fetch_post_metadata = lambda post_id, **kwargs: self.fail("metadata should not be fetched")

        post_ids = downloader.fetch_fanclub_posts(FantiaClub("78613"))

        self.assertEqual(["10", "11"], post_ids)

    def test_month_filter_resumes_collection_from_saved_page(self):
        pages = {
            1: post_page(post_card("10", "2021-12-31 05:31")),
            2: post_page(post_card("12", "2021-12-15 10:00")),
            3: post_page(post_card("13", "2021-11-30 10:00")),
        }
        post_dates = {
            "10": "Fri, 10 Dec 2021 22:38:36 +0900",
            "12": "Wed, 15 Dec 2021 10:00:00 +0900",
            "13": "Tue, 30 Nov 2021 10:00:00 +0900",
        }
        db = FakeCrawlDb(
            state={"crawl_key": "unused", "fanclub": "78613", "next_page": 2, "completed": 0},
            matched_post_ids=["10"],
        )
        downloader = self.make_downloader(pages, post_dates, [(2021, 12)], db=db)

        post_ids = downloader.fetch_fanclub_posts(FantiaClub("78613"))

        self.assertEqual(["10", "12"], post_ids)
        self.assertEqual([2, 3], downloader.requested_pages)

    def test_month_filter_reuses_cached_post_metadata(self):
        pages = {
            1: post_page(post_card("10", "2021-12-31 05:31")),
            2: post_page(post_card("13", "2021-11-30 10:00")),
        }
        db = FakeCrawlDb(cached_metadata={
            "10": {
                "post_id": "10",
                "posted_at": "Fri, 10 Dec 2021 22:38:36 +0900",
                "converted_at": "2021-12-31T05:31:47.000+09:00",
                "matched_month": 1,
                "error": None,
            }
        })
        downloader = self.make_downloader(pages, {}, [(2021, 12)], db=db)
        downloader.fetch_post_metadata = lambda post_id, **kwargs: self.fail("cached metadata should be reused")

        post_ids = downloader.fetch_fanclub_posts(FantiaClub("78613"))

        self.assertEqual(["10"], post_ids)


if __name__ == "__main__":
    unittest.main()