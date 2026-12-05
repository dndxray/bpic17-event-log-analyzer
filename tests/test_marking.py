import pm4py

from discovery import marking_text
from synthetic_log import LogBuilder


def _log():
    builder = LogBuilder()
    for i in range(3):
        builder.trace(f"a{i}", "register", "check", "decide", "close")
    return builder.build()


def test_marking_text_lists_places_and_tokens():
    net, im, fm = pm4py.discover_petri_net_inductive(_log())
    initial = marking_text(im)
    final = marking_text(fm)
    assert initial != "(kosong)" and final != "(kosong)"
    assert ":1" in initial and ":1" in final
    assert initial != final


def test_marking_text_empty():
    assert marking_text(None) == "(kosong)"
    assert marking_text({}) == "(kosong)"