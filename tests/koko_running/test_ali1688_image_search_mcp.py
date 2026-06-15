from __future__ import annotations

import base64
import importlib.util
import logging
import os
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "docs" / "koko-running" / "p0-implementation" / "ali1688_image_search_crawler_direct.py"
VENDOR_IMAGE_PATH = ROOT / "docs" / "koko-running" / "p0-implementation" / "vendor" / "1688_image_search_crawler-main" / "img.jpg"


def load_module():
    spec = importlib.util.spec_from_file_location("ali1688_image_search_crawler_direct", MODULE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeRequestError(RuntimeError):
    pass


class FakeBannedError(RuntimeError):
    pass


class FakeStatusError(RuntimeError):
    pass


class FakeImgSearch:
    last_call = {}

    def __init__(self, offers):
        self.offers = offers

    @classmethod
    def init_for_url(cls, value, api, max_page, max_size):
        cls.last_call = {"source_type": "url", "value": value, "api": api, "max_page": max_page, "max_size": max_size}
        return cls(fake_offers(max_size))

    @classmethod
    def init_for_file(cls, value, api, max_page, max_size):
        cls.last_call = {"source_type": "path", "value": value, "api": api, "max_page": max_page, "max_size": max_size}
        return cls(fake_offers(max_size))

    @classmethod
    def init_for_b64(cls, value, api, max_page, max_size):
        cls.last_call = {"source_type": "base64", "value": value, "api": api, "max_page": max_page, "max_size": max_size}
        return cls(fake_offers(max_size))

    def __iter__(self):
        yield self.offers


class BlockedImgSearch(FakeImgSearch):
    @classmethod
    def init_for_url(cls, value, api, max_page, max_size):
        raise FakeBannedError("1688 returned verification or anti-bot content")


class ErrorImgSearch(FakeImgSearch):
    @classmethod
    def init_for_url(cls, value, api, max_page, max_size):
        raise FakeRequestError("network failure: ConnectTimeout")


def fake_loader(cls=FakeImgSearch):
    return cls, FakeRequestError, FakeBannedError, FakeStatusError


def fake_offers(count):
    return [
        {
            "offer_id": str(1000 + idx),
            "product_url": f"https://detail.1688.com/offer/{1000 + idx}.html",
            "image_url": "https://img.example/item.jpg",
            "subject": "candidate",
            "price": 1.23,
            "quantity_begin": 2,
            "quantity_begin_unit": "件",
            "province": "广东",
            "city": "深圳",
            "company_name": "factory",
            "shop_url": "https://factory.1688.com",
            "quantity_prices": [{"quantity": "2~9", "price": 1.23}],
            "credit_text": "AAA",
        }
        for idx in range(1, count + 1)
    ]


def test_requires_exactly_one_image_input():
    module = load_module()
    result = module.search_1688_by_image_impl(crawler_loader=fake_loader)
    assert result["status"] == "error"
    assert "exactly one" in result["blocker"]

    result = module.search_1688_by_image_impl(
        image_url="https://example.com/a.jpg",
        image_path="/tmp/a.jpg",
        crawler_loader=fake_loader,
    )
    assert result["status"] == "error"
    assert "exactly one" in result["blocker"]


def test_max_candidates_is_capped_to_ten_and_result_is_structured():
    module = load_module()
    result = module.search_1688_by_image_impl(
        image_url="https://example.com/a.jpg",
        max_candidates=99,
        crawler_loader=fake_loader,
    )
    assert FakeImgSearch.last_call["api"] is True
    assert FakeImgSearch.last_call["max_size"] == 10
    assert result["status"] == "completed"
    assert result["candidate_count"] == 10
    assert len(result["candidates"]) == 10
    assert result["source_image"] == {"type": "url", "value_redacted": "https://example.com/a.jpg"}


def test_vendor_cookie_logs_are_suppressed(capsys):
    module = load_module()

    class LoggingImgSearch(FakeImgSearch):
        @classmethod
        def init_for_url(cls, value, api, max_page, max_size):
            logging.getLogger("ImgSearch").info("设置cookie _m_h5_tk值: secret-token")
            logging.getLogger("ImgSearch").info("设置cookie cna值: secret-cookie")
            return super().init_for_url(value, api, max_page, max_size)

    logger = logging.getLogger("ImgSearch")
    handler = logging.StreamHandler()
    handler.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    try:
        result = module.search_1688_by_image_impl(
            image_url="https://example.com/a.jpg",
            max_candidates=1,
            crawler_loader=lambda: fake_loader(LoggingImgSearch),
        )
    finally:
        logger.removeHandler(handler)

    captured = capsys.readouterr()
    assert result["status"] == "completed"
    assert "secret-token" not in captured.err
    assert "secret-cookie" not in captured.err
    assert "secret-token" not in captured.out
    assert "secret-cookie" not in captured.out


def test_normalize_offer_maps_zip_crawler_fields_to_koko_contract_fields():
    module = load_module()
    offer = {
        "offer_id": 577263004512,
        "image_url": "https://cbu01.alicdn.com/item.jpg",
        "subject": "手机防水袋",
        "province": "广东",
        "city": "深圳",
        "company_name": "深圳样例工厂",
        "shop_url": "https://shop.1688.com",
        "price": 7.5,
        "quantity_begin": 2,
        "quantity_begin_unit": "件",
        "quantity_prices": [{"quantity": "2~9", "price": 7.5}],
        "credit_text": "AAA",
    }
    result = module.normalize_offer(offer, 1)
    assert result["rank"] == 1
    assert result["offer_id"] == "577263004512"
    assert result["product_url"] == "https://detail.1688.com/offer/577263004512.html"
    assert result["image_url"] == "https://cbu01.alicdn.com/item.jpg"
    assert result["title"] == "手机防水袋"
    assert result["price"] == 7.5
    assert result["moq"] == 2
    assert result["province"] == "广东"
    assert result["company_name"] == "深圳样例工厂"
    assert result["quantity_prices"] == [{"quantity": "2~9", "price": 7.5}]
    assert result["credit_text"] == "AAA"
    assert result["evidence_source"] == "1688_image_search"


def test_base64_source_is_redacted_and_not_echoed():
    module = load_module()
    encoded = base64.b64encode(b"fake-image-bytes").decode("ascii")
    result = module.search_1688_by_image_impl(
        image_base64=encoded,
        max_candidates=1,
        crawler_loader=fake_loader,
    )
    assert result["status"] == "completed"
    assert result["source_image"]["type"] == "base64"
    assert encoded not in str(result)
    assert result["source_image"]["value_redacted"].startswith("base64:")


def test_blocked_and_error_responses_are_structured():
    module = load_module()
    blocked = module.search_1688_by_image_impl(
        image_url="https://example.com/a.jpg",
        crawler_loader=lambda: fake_loader(BlockedImgSearch),
    )
    assert blocked["status"] == "blocked"
    assert blocked["candidate_count"] == 0
    assert blocked["candidates"] == []
    assert "verification" in blocked["blocker"]

    errored = module.search_1688_by_image_impl(
        image_url="https://example.com/a.jpg",
        crawler_loader=lambda: fake_loader(ErrorImgSearch),
    )
    assert errored["status"] == "error"
    assert errored["candidate_count"] == 0
    assert "ConnectTimeout" in errored["blocker"]


def test_invalid_mode_returns_error_without_network():
    module = load_module()
    result = module.search_1688_by_image_impl(
        image_url="https://example.com/a.jpg",
        mode="other",
        crawler_loader=fake_loader,
    )
    assert result["status"] == "error"
    assert "mode" in result["blocker"]


@pytest.mark.skipif(
    os.getenv("KOKO_RUN_1688_IMAGE_SEARCH_LIVE") != "1",
    reason="live 1688 smoke is opt-in",
)
def test_live_smoke_opt_in_by_environment():
    module = load_module()
    result = module.search_1688_by_image_impl(
        image_path=str(VENDOR_IMAGE_PATH),
        max_candidates=1,
        timeout_seconds=30,
    )
    assert result["status"] in {"completed", "blocked", "error"}
    assert result["query_mode"] == "1688_image_search"
    assert result["candidate_count"] <= 1
