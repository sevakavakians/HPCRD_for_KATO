"""The ADIOS reference run: reading madios's grammar and laying its units back over the words.

The grammar text here is made up, in the format madios prints. The program itself is run only
when MADIOS names a built copy of it.
"""
import os
import pathlib

import pytest

from experiments.adios_reference import (by_kind, corpus_lines, lay_out, layouts, measure, read_grammar,
                                         run_program, shape)

PRINTED = """
BEGIN CORPUS ----------
fly to boston today
END CORPUS ----------
Lexicon 7: E[boston | P9]   ------->  1  [8]

Time elapsed: 0.01 seconds

S _
3 E7 --> boston
2 E7 --> P9
1 P8 --> to E7
1 P9 --> new york
1 S --> fly P8 today
1 S --> go P8
1 S --> stay here
"""
DATA = [(['fly', 'to', 'boston', 'today'], [('city', 2, 3)]),
        (['go', 'to', 'new', 'york'], [('city', 2, 4)]),
        (['stay', 'here'], [('time', 1, 2)])]


def test_the_corpus_is_written_between_the_two_marks():
    assert corpus_lines(DATA)[1] == ' * go to new york # '


@pytest.mark.parametrize('token', ['*', '#', 'E12', 'P3', 'two words', ''])
def test_a_token_that_would_be_misread_is_refused(token):
    with pytest.raises(ValueError):
        corpus_lines([(['go', token], [])])


def test_an_empty_sentence_is_refused():
    with pytest.raises(ValueError):
        corpus_lines([([], [])])


def test_the_grammar_is_read_in_the_order_printed():
    classes, patterns, rewritten = read_grammar(PRINTED)
    assert classes == {'E7': ['boston', 'P9']}
    assert patterns == {'P8': ['to', 'E7'], 'P9': ['new', 'york']}
    assert rewritten == [['fly', 'P8', 'today'], ['go', 'P8'], ['stay', 'here']]


def test_output_without_a_grammar_is_refused():
    with pytest.raises(ValueError):
        read_grammar('BEGIN CORPUS ----------\n')


def test_a_line_that_is_not_a_rule_is_refused():
    with pytest.raises(ValueError):
        read_grammar('S _\n1 S --> a b\nsomething else\n')


def test_units_get_the_spans_of_the_words_they_stand_for():
    classes, patterns, rewritten = read_grammar(PRINTED)
    units, several = lay_out(DATA, classes, patterns, rewritten)
    assert units[0] == [('P', 'P8', 1, 3), ('E', 'E7', 2, 3)]
    assert units[1] == [('P', 'P8', 1, 4), ('E', 'E7', 2, 4), ('P', 'P9', 2, 4)]
    assert units[2] == []
    assert several == 0


def test_a_rewritten_sentence_must_give_back_its_words():
    classes, patterns, rewritten = read_grammar(PRINTED)
    wrong = [DATA[0], (['go', 'to', 'old', 'york'], []), DATA[2]]
    with pytest.raises(ValueError):
        lay_out(wrong, classes, patterns, rewritten)


def test_as_many_rewritten_sentences_as_sentences():
    classes, patterns, rewritten = read_grammar(PRINTED)
    with pytest.raises(ValueError):
        lay_out(DATA[:2], classes, patterns, rewritten)


def test_two_ways_of_laying_a_sentence_out_are_counted_and_the_first_printed_is_kept():
    classes = {'E5': ['x', 'P7'], 'E6': ['P8', 'z']}
    patterns = {'P7': ['x', 'y'], 'P8': ['y', 'z']}
    ways = layouts(['E5', 'E6'], ['x', 'y', 'z'], classes, patterns)
    assert ways == [[('E', 'E5', 0, 1), ('E', 'E6', 1, 3), ('P', 'P8', 1, 3)],
                    [('E', 'E5', 0, 2), ('P', 'P7', 0, 2), ('E', 'E6', 2, 3)]]
    units, several = lay_out([(['x', 'y', 'z'], [])], classes, patterns, [['E5', 'E6']])
    assert units == [ways[0]] and several == 1


def test_a_value_is_found_when_it_is_exactly_one_class_place():
    classes, patterns, rewritten = read_grammar(PRINTED)
    units, _several = lay_out(DATA, classes, patterns, rewritten)
    result = measure(DATA, units)
    places, either = result['class places'], result['units of either kind']
    assert places['values'] == 3
    assert places['values that are exactly one variable'] == 2          # boston; new york
    assert places['variables marked'] == 2 and places['variables that are exactly a value'] == 1.0
    assert either['values that are exactly one variable'] == 2
    assert either['variables marked'] == 4                              # (1,3) (2,3) in the first; (1,4) (2,4) in the second
    assert result['sentences with a unit'] == 0.667 and result['words under a unit'] == 0.5


def test_a_value_that_is_a_pattern_and_no_class_place_counts_for_units_only():
    patterns = {'P3': ['new', 'york']}
    data = [(['to', 'new', 'york'], [('city', 1, 3)])]
    units, _several = lay_out(data, {}, patterns, [['to', 'P3']])
    result = measure(data, units)
    assert result['class places']['values that are exactly one variable'] == 0
    assert result['class places']['variables marked'] == 0
    assert result['class places']['variables that are exactly a value'] is None
    assert result['units of either kind']['values that are exactly one variable'] == 1


def test_the_second_half_is_measured_on_its_own():
    classes, patterns, rewritten = read_grammar(PRINTED)
    units, _several = lay_out(DATA, classes, patterns, rewritten)
    later = measure(DATA, units, 2)
    assert later['sentences'] == 1 and later['class places']['values'] == 1
    assert later['class places']['values that are exactly one variable'] == 0


def test_by_kind_and_the_shape_of_the_grammar():
    classes, patterns, rewritten = read_grammar(PRINTED)
    units, _several = lay_out(DATA, classes, patterns, rewritten)
    kinds = by_kind(DATA, units)
    assert kinds['city'] == {'values': 2, 'exactly one class place': 1.0, 'exactly one unit': 1.0}
    assert kinds['time'] == {'values': 1, 'exactly one class place': 0.0, 'exactly one unit': 0.0}
    assert shape(classes, patterns, units) == {
        'classes': 1, 'class members': 2, 'largest class': 2, 'classes with a pattern among their members': 1,
        'patterns': 2, 'patterns with a class inside': 1, 'units used in a sentence': 3, 'class places of one word': 0.5}


@pytest.mark.skipif(not os.environ.get('MADIOS'), reason='MADIOS does not name a built madios program')
def test_the_program_rewrites_every_sentence_and_gives_the_same_grammar_twice(tmp_path):
    names = ['ann', 'bob', 'cy', 'dee']
    places = ['rome', 'oslo', 'lima', 'bonn']
    data = [(['fly', names[i % 4], 'to', places[(i // 4) % 4], 'on', 'monday'], [('city', 3, 4)]) for i in range(16)]
    data += [(['is', 'it', 'far', 'to', places[i % 4]], [('city', 4, 5)]) for i in range(8)]
    corpus = tmp_path / 'corpus.txt'
    corpus.write_text('\n'.join(corpus_lines(data)) + '\n')
    program = pathlib.Path(os.environ['MADIOS'])
    first, _seconds = run_program(program, corpus, (0.9, 0.01, 5, 0.65))
    second, _seconds = run_program(program, corpus, (0.9, 0.01, 5, 0.65))
    grammar = read_grammar(first)
    assert grammar == read_grammar(second)
    units, _several = lay_out(data, *grammar)
    assert len(units) == len(data)
