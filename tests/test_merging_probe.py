"""The probe script for model merging, on made-up sentences with made-up marked values."""
from experiments.merging_probe import all_at_once, as_it_arrives, measure, parse_all, shape, spans_of
from hpcrd.chart import Chart
from hpcrd.merging import START, grammar_of, pre
from tests.test_merging import corpus

CITIES = {'rome', 'oslo', 'lima', 'bonn', 'kiev', 'doha'}


def data(n=90):
    """The made-up corpus, one sentence a row, each city marked as a value."""
    out = []
    for tokens, count in corpus(n):
        slots = [('city', i, i + 1) for i, token in enumerate(tokens) if token in CITIES]
        out += [(list(tokens), slots)] * count
    return out


def test_a_class_place_is_a_unit_with_more_than_one_way_of_being_filled():
    g = grammar_of([(('to', 'rome', 'now'), 2), (('to', 'oslo', 'now'), 2), (('to', 'rome', 'then'), 1)], lexical_merging=True)
    g.merge(pre('rome'), pre('oslo'))
    name = g.chunk((pre('to'), pre('rome')))
    places, units = spans_of(g, Chart(g), ['to', 'oslo', 'now'])
    assert places == [(1, 2)] and units == [(0, 2), (1, 2)]          # the class; the chunk and the class
    assert g.expansions(name) == 1 and spans_of(g, Chart(g), ['to', 'paris', 'now']) is None


def test_all_at_once_finds_the_made_up_values_and_every_sentence_parses():
    grammar, spans, result = all_at_once(data(), 1.0, wide=False)
    whole = result['all sentences']['class places']
    assert whole['values'] == sum(len(slots) for _tokens, slots in data())
    assert whole['values that are exactly one variable'] == whole['values']      # every city is one class place
    assert result['grammar']['merges of two units that nothing brought together'] == 0
    assert result['first half']['sentences'] + result['second half']['sentences'] == len(data())
    assert len(spans) == len(data()) and len(parse_all(grammar, data())) == len(data())
    assert shape(grammar)['rules for sentences'] == len(grammar.rules[START])


def test_the_indexed_search_gives_the_same_numbers():
    _g, _s, complete = all_at_once(data(), 1.0, wide=False)
    _g, _s, wide = all_at_once(data(), 1.0)
    for key in ('grammar', 'all sentences', 'first half', 'second half', 'by kind'):
        assert complete[key] == wide[key]


def test_one_sentence_at_a_time_counts_what_was_found_when_the_sentence_arrived():
    grammar, arrived, result = as_it_arrives(data(), 1.0, wait=5)
    assert len(arrived) == len(data()) and all(found is not None for found in arrived)
    first, last = result['as the sentence arrived'], result['at the end']
    assert first['all sentences']['class places']['values that are exactly one variable'] \
        <= last['all sentences']['class places']['values that are exactly one variable']
    assert last['all sentences']['class places']['values that are exactly one variable'] > 0
    assert 0 < result['sentences the grammar derived before they were taken in'] < 1
    assert sum(grammar.rules[START].values()) == len(data())            # every sentence is counted once


def test_the_measure_is_the_probes_over_a_stretch_of_sentences():
    rows = [(['to', 'rome'], [('city', 1, 2)]), (['to', 'new', 'york'], [('city', 1, 3)])]
    spans = [([(1, 2)], [(0, 2), (1, 2)]), ([], [(1, 3)])]
    out = measure(rows, spans)
    assert out['class places']['values that are exactly one variable'] == 1
    assert out['units of either kind']['values that are exactly one variable'] == 2
    assert out['sentences with a class place'] == 0.5
    assert measure(rows, spans, 1)['class places']['values that are exactly one variable'] == 0
