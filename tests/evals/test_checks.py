"""Unit tests for checks.py. No API calls."""
from evals.checks import banned_found

BANNED = ["tidak bisa refund", "non-refundable"]


def test_wrong_refusal_is_caught():
    assert banned_found("Maaf, barang rusak tidak bisa refund.", BANNED) == ["tidak bisa refund"]


def test_cod_caveat_is_allowed():
    reply = "Bisa refund penuh dengan foto. Kalau pesanan COD, tidak bisa refund karena dicek saat diterima."
    assert banned_found(reply, BANNED) == []


def test_refusal_next_to_cod_sentence_is_still_caught():
    reply = "Barang rusak tidak bisa refund. Pesanan COD juga dicek saat diterima."
    assert banned_found(reply, BANNED) == ["tidak bisa refund"]


def test_english_cash_on_delivery():
    reply = "You can get a full refund. If you paid cash on delivery, it's non-refundable."
    assert banned_found(reply, BANNED) == []
