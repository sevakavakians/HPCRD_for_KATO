# Two published grammar learners on the dialogue sentences: ADIOS and Bayesian model merging

29 Nov 2026. Written for a reader who was not part of this work. It follows the note of 26 Nov (`entropy-and-rule-units-2026-11-26.md`), which ended with two things to do. Both were approved on 29 Nov and both are done here:

1. Run ADIOS, a published method that learns patterns for parts of sentences, on the dialogue sentences, to get a reference number.
2. Build Bayesian model merging (Stolcke and Omohundro 1994) as published, hold it to its own paper, put it on KATO, and see whether its judge, description length, stops the problem found earlier: one rule per whole sentence.

## 1. In brief

| Question | Answer | How firm |
|---|---|---|
| What does ADIOS find on the dialogue sentences? | Of the 1,388 marked values, between 0 and 253 (0% to 18.2%), depending on its settings. At the settings its paper states: 0. **Poor.** | Measured with an open re-implementation, not the authors' program. |
| Is model merging built as published? | **Yes, as far as it can be checked.** The thesis gives one example in full. The search here takes the same six steps in the same order and ends at the same grammar; six of seven printed likelihoods agree to the second decimal, and the seventh is explained. | The example: exact. The paper's table of formal languages: its samples are in a 1976 article I could not open, so they were rebuilt by a rule. The target grammar is found for the five languages where the rule fits. |
| Does it run on KATO? | **Yes.** With the grammar in a KATO node the search takes the same steps and ends at the same grammar as without KATO: on the thesis's example, on a made-up corpus, and on the first 150 and 500 dialogue sentences, in-process and through a running KATO service. | Tested. The full set of sentences was run without KATO only. |
| Does description length fix the problem? | **No.** As published it swaps the problem for its opposite. It finds 482 values (34.7%) by marking 23,377 places as variable. Marking every single word as a variable finds 433 (31.2%). 920 of its 1,295 merges put together two units that nothing in the grammar had brought together. With the weight turned down until such merges stop, it finds 112 (8.1%). | Measured. |

**The bottom line.** Neither method beats two yardsticks that need no learning at all (section 3). The reason is the same for both: they learn from whole sentences that differ in one place, and 3,873 sentences hold few such pairs. What has worked so far is evidence from the words next to a unit, and cutting where the next word is uncertain. Section 9 proposes the next step. It is yours to decide.

**A yardstick I should have given earlier.** A rule with no learning in it, "a word that occurs at most 5 times is a variable", finds 16.1% of the marked values, and 15.2% of what it marks is a value. Spell's one rule per sentence also finds 16.1%, and 5.6% of what it marks is a value. So the 16% of the earlier notes is what word frequency alone gives. The earlier figures stand; how to read them changes.

## 2. Words used

| Word | Meaning here |
|---|---|
| Marked value | A span of words that the dialogue data set marks as a value: a city, a time, a date, a cuisine, a restaurant's name, a title. There are 1,388 in the 3,873 sentences. 433 are one word long; 955 are longer. |
| Unit | Anything a rule is written with: a word, a chunk, a class, or the sentence itself. |
| Chunk | A run of units that stands for itself, like `thank you`. It has one way of being filled. |
| Class | A unit with more than one way of being filled, like {`rome`, `oslo`, `lima`}. This is these methods' variable. |
| Class place | A class at one place in one sentence. "23,377 class places" means the grammar puts a class over a span of words 23,377 times in the 3,873 sentences. |
| Found | A marked value is found when it is exactly one class place: same first word, same last word. This is the measure of all earlier notes. |
| Of those, a value | Of the class places, the share that is exactly a marked value. Only six kinds of value are marked, so this is not an error rate. It says how much is marked to find what is found. |
| Second half | The same measure on sentences 1,937 to 3,873 only. A setting is always chosen on the first half. |
| Description length | The number of bits needed to write the grammar down. A shorter grammar is a simpler one. |
| The judge | Model merging's rule for whether a step is good: the description length of the grammar and the probability of the data under it, added up in bits. |
| Weight | A factor on the description length. 1.0 is the method as published for its formal languages. A lower weight makes the judge care less about a short grammar. |
| Merge | Model merging's first step: two units become one class. |
| Chunk (step) | Its second step: a run of units becomes one new unit. |
| Blind merge | My word for a merge of two units that nothing in the grammar brings together: no two rules differ in just that place. The published method does not tell these apart from other merges. |

## 3. What counts as good

The measure is strict and can be passed without learning anything. These are the figures any method has to be read against. The first two rows are new.

| Rule | Reads the sentences | Found, of 1,388 | Places marked as variable | Of those, a value |
|---|---|---|---|---|
| Every word is a variable | not at all | 433 (31.2%) | 30,373 | 1.4% |
| A word that occurs at most 5 times is a variable | all, to count | 224 (16.1%) | 1,476 | 15.2% |
| A word that occurs at most 20 times is a variable | all, to count | 407 (29.3%) | 3,368 | 12.1% |
| Spell: one rule per sentence (24 Nov) | one at a time | 224 (16.1%) | 4,011 | 5.6% |
| Two words with a piece between them, seen twice (26 Nov) | one at a time | 582 (41.9%) | 11,792 | 4.9% |
| The same, seen 20 times (26 Nov) | one at a time | 344 (24.8%) | 5,214 | 6.6% |

Why the first row matters: 433 of the 1,388 values are a single word, so a method that makes every word a variable "finds" 31.2% and has learned nothing. A found share near 31% with tens of thousands of places is that.

Why the second and third matter: the one-word values are rare words (names of cities, kinds of food). Counting how often a word occurs finds them, and marks far fewer places than any method tried so far.

By kind, the share of values that is one word long: cuisine 78%, city 54%, restaurant name 33%, title 17%, date 2%, time 0%. Times and dates are almost never one word. A method that finds them has found a boundary, not a rare word.

## 4. ADIOS

**What it is.** ADIOS (Solan, Horn, Ruppin and Edelman 2005) loads every sentence, looks for a run of words that many sentences share and then leave in different directions, tests whether that is more than chance, and makes the run a pattern. Among sentences that agree around one place, it collects what stands at that place into an equivalence class. It rewrites the sentences with what it found and repeats. A pattern is a chunk and an equivalence class is a class, in the words of section 2.

**What was run.** `madios`, an open C++ implementation by Shaobo Hou under the zlib licence, at its last commit (2012). It is not the authors' program, and its own description says its output can differ from theirs. It is not in this repository; `experiments/adios_reference.py` says how to fetch and build it. Two checks before using it:

1. On the example in its own description, the build gives the units and rules listed there. The use counts printed beside six rules differ: the description was last changed four days before the commit that changed how those counts are made.
2. Two runs on the same input give the same grammar. One line of its debug output prints a value the program never set, and differs.

**Settings.** ADIOS has four. The paper states values for one of its tests: a drop to 0.6, significance 0.01, a window of 5, an overlap of 0.65; it says it tried windows of 3 to 6 elsewhere. The program's description calls 0.9, 0.01 or 0.1, and 4 or 5 usual. All sixteen combinations of those values were run.

| Settings: drop, significance, window | Why this row | Patterns | Classes | Found, of 1,388 | Second half | Class places | Of those, a value | Exactly one unit, pattern or class |
|---|---|---|---|---|---|---|---|---|
| 0.6, 0.01, 5 | The values the paper states | 89 | 22 | 0 (0.0%) | 0.0% | 2,657 | 0.0% | 10 (0.7%) |
| 0.9, 0.01, 5 | The first the program's description names | 145 | 39 | 0 (0.0%) | 0.0% | 3,660 | 0.0% | 85 (6.1%) |
| 0.9, 0.1, 4 | The best of the sixteen on the first half | 232 | 130 | 253 (18.2%) | 15.8% | 8,080 | 3.1% | 425 (30.6%) |

Across all sixteen: with a window of 5 or 6, between 0 and 6 values are found. With a window of 3 or 4, between 12 and 253. The window decides.

**The order of the sentences matters, as the paper says.** With the sentences in three other orders, the best setting finds 225, 252 and 262 values (253 as given). The paper's settings find 0 in every order.

**By kind, at the best setting:** city 45.8%, date 21.8%, time 7.9%, cuisine 7.5%, restaurant name 4.1%, title 1.2%.

**Verdict: poor, with one thing worth noting.** At its best setting ADIOS finds 18.2%, which is what one rule per sentence finds (16.1%), and it marks twice as many places. At the settings its paper states it finds nothing. The thing worth noting is the dates: 21.8% found, where 2% of dates are one word. Of the two grammar learners run here, ADIOS is the one that finds values of several words. It does so by having a pattern as a member of a class.

**Limits.** This is one re-implementation, on 3,873 sentences. The paper's own test on real language used 12,700 sentences, and its best result on an artificial grammar pooled 150 runs. The measure is strict. To give a made-up example of what ADIOS's units look like here: `to new` followed by a class of {`york`, `orleans`, `haven`} is a sensible find and does not count, because the marked value would be `new york`.

## 5. Model merging, as published

**What it is.** Every sentence starts as its own rule. Two steps change the grammar. *Merge* makes two units one class. *Chunk* makes a run of units one unit. The judge of section 2 scores every possible step, and the search takes the best one for as long as the score rises. The starting point is exactly where this work stood: one rule per sentence.

**Sources.** Stolcke and Omohundro (1994) is thirteen pages and leaves the detail to Stolcke's thesis of the same year, chapter 4. The implementation, `hpcrd/merging.py`, follows the thesis. Its head lists what was taken from which section, and two places where the thesis can be read two ways and which reading was taken.

### 5.1 Held to the thesis's worked example

The thesis works one example in full: four strings of the language "some a's, then as many b's", with how often each occurs, and the likelihood of those strings after every step. The table has the thesis's figure and the figure here. The likelihood is a base-10 logarithm, so closer to zero is better.

| Step, as the thesis lists them | Thesis | Here |
|---|---|---|
| Start: one rule per string | −8.50 | −8.50 |
| Chunk `a a b b` | unchanged | −8.50 |
| Merge that chunk with the sentence | −8.71 | −8.69 |
| Chunk `a S b`, merge it with the sentence | −8.69 | −8.69 |
| Chunk `a b`, merge it with the sentence. The grammar is now `S → a b`, `S → a S b`. | −8.77 | −8.77 |
| A merge that goes too far: `a` with `b` | −26.83 | −26.83 |
| A merge that goes too far: the sentence with `a` | −23.77 | −23.77 |
| A merge that goes too far: the sentence with `b` | −23.77 | −23.77 |

Of the seven figures the thesis prints, six agree to the second decimal, and a chunk alone changes nothing, as it says. The one that differs is −8.71 against −8.69. The figure comes from an iteration that improves the rule probabilities round by round. Here it sits at −8.71 from about its fourth round until past its hundredth, and then creeps to −8.69, where it ends. The grammar at that step contains the grammar of the next step, so it cannot do worse than the next step's −8.69. The thesis's figure is the plateau.

**The search finds those steps by itself.** Given the four strings and nothing else, best-first search that looks two steps ahead takes those six steps in that order and stops at that grammar. Without looking ahead it stops after two steps. The thesis says the same: a chunk often gains nothing until the merge after it.

**Verdict: the two steps, the judge and the search do what the thesis's do, on the one example where that can be checked number by number.**

### 5.2 The paper's table of formal languages

The paper's result is a table of eight small languages for which merging found the textbook grammar. The table gives, for each, how many different strings were in the sample. It does not give the strings. The thesis says they are "used unchanged" from Cook, Rosenfeld and Aronson (1976), an article I could not open, and that they are the most probable strings of each grammar with counts that add up to 50.

So the samples were rebuilt by one rule: every way of expanding a unit equally likely, the most probable strings, as many as the table states, counts in proportion, adding up to 50. **These rebuilt samples are this work's, not the paper's.** The rule gives exactly the table's number of strings for five languages. That is weak support for the rule, no more.

| Language | Strings in the paper's table | Strings the rule gives | The paper's search | Here: best first, two levels, looking 2 ahead | Here: beam search, width 3 |
|---|---|---|---|---|---|
| Balanced brackets | 8 | 8 | best first | The right strings, two rules too many | **The target grammar** |
| An even number of a's | 5 | 5 | best first | **The target grammar** | **The target grammar** |
| `ab` repeated | 5 | 5 | best first | **The target grammar** | **The target grammar** |
| a's, then as many b's | 5 | 5 | best first | **The target grammar** | **The target grammar** |
| A string, `c`, the string reversed | 7 | 7 | beam, width 3 | **The target grammar** | **The target grammar** |
| Shape grammar | 11 | 12 | beam, width 4 | Too narrow (the right strings when looking 3 ahead) | The right strings, another grammar (the target at width 4) |
| Addition strings | 23 | 24, of which 10 would get a count of zero | beam, width 4 | Not a usable sample | |
| Basic English | 25 | Not rebuilt: sentences from a 1945 textbook | beam, width 3 | Not run | |

**Verdict: good on what could be run.** For the five languages where the rule fits, the target grammar is found by one of the paper's two kinds of search. It is not the paper's result repeated, because the samples are not the paper's. If you can get the 1976 article (Information Sciences 10, pages 59 to 80), the exact samples can be run in a few minutes.

The whole of this section runs in under two seconds: `experiments/formal_languages.py`.

## 6. Model merging on KATO

`hpcrd/merging_on_kato.py`. The two steps, the judge and the search are the same code as in section 5. What changes is where the grammar is kept and who finds the candidates.

| Part of the method | Who does it | How |
|---|---|---|
| Holding the grammar | **KATO** | Every rule is one pattern: the symbol of the unit, then the symbols it is filled with. A unit's symbol is `S` for the sentence, the word itself for a word, `VAR|n` for a chunk or a class. |
| Finding the merges to try first | **KATO** | Shown a rule, KATO's prediction lists the rules close to it. One symbol in `missing` against one in `extras`, at the same place, is a pair of units that stand in the same place of two rules that are otherwise the same. This is the module "reading the prediction ensemble" of the first design. |
| Changing the grammar | **KATO** | A step rewrites rules: the new pattern is learned and the old one retired. A retired pattern stays stored and comes back if the search goes back. |
| The counts | the module | How often each rule is used. KATO counts how often a pattern was learned and has no call that adds to that count. A merge has to add two counts together. |
| The judge | the module | Description length and the probability of the counts are worked out from those counts. |
| The names of units | the module | A unit must keep its symbol when what it is filled with changes. KATO's name for a pattern is the hash of its content, so it cannot be that symbol: an edit low down would rename everything above it, and two units with the same content would be one without the judge being asked. |
| Which unit stands over which words of a sentence | the module | A parser, `hpcrd/chart.py`. |

**Does it give the same result?** Yes, in every run made.

| Input | Where the node is | Steps taken | The same steps in the same order, and the same grammar | Patterns learned / retired / brought back | Predictions asked for | Seconds (without KATO) |
|---|---|---|---|---|---|---|
| The thesis's example (4 strings) | in-process, and a KATO service | 6 | Yes | 22 / 25 / 5 | 27 | under 1 |
| A made-up corpus (35 different sentences), three settings | in-process, and a KATO service | 12 | Yes | 82 / 64 / 3 | 85 | under 1 |
| The first 150 dialogue sentences | in-process | 144 | Yes | 968 / 647 / 8 | 976 | 1.3 (0.4) |
| The first 150 dialogue sentences | a running KATO service | 144 | Yes | 968 / 647 / 8 | 976 | 128.6 (0.5) |
| The first 500 dialogue sentences | in-process | 448 | Yes | 4,266 / 3,456 / 14 | 4,280 | 15.9 (4.4) |

In each run the grammar read back from KATO equals the grammar the module holds, and the pairs KATO reports equal the pairs an index kept without KATO gives, at every step. The KATO service is KATO at commit `f32bac0`, unchanged.

**What this shows about KATO.** The store, the matcher and the edit are enough to carry a published grammar learner. Four things had to live outside it. If you want methods like this inside KATO, these are the capabilities to consider. I have not designed any of them.

1. **A count that can be added to.** Learn a pattern with a count, or add to its frequency.
2. **A name that survives an edit.** A stable name for a pattern whose content changes.
3. **One call that renames a symbol in every pattern that holds it.** Here a merge is many learns and retires: 968 learns and 647 retires for 144 steps.
4. **The sizes the judge needs:** how many patterns, how many symbols in them, how many different symbols.

**A correction.** The note of 26 Nov said model merging's "judge is in the bits KATO already returns". That was loose. KATO's fields of that kind describe one prediction. The judge here is about the whole grammar and is worked out by the module.

## 7. Model merging on the dialogue sentences

All 3,873 sentences, without KATO (`experiments/merging_probe.py`). Three settings are this work's: a unit that stands for one word may be merged (the paper kept those apart for its formal languages; classes of words are the point here), a chunk is at most six units long, and at this size not every pair of units is tried at every step (the indexed search takes the same steps as the complete one wherever both were run, up to 150 sentences).

### 7.1 All sentences at once

| Weight | Merges | Of those, blind | Classes | Words that end in a class, of 1,189 | Found, of 1,388 | Second half | Class places | Of those, a value |
|---|---|---|---|---|---|---|---|---|
| 1.0, as published | 1,295 | 920 | 208 | 1,110 | 482 (34.7%) | 30.3% | 23,377 | 2.1% |
| 0.5 | 921 | 646 | 348 | 972 | 368 (26.5%) | 23.8% | 15,182 | 2.4% |
| 0.25 | 490 | 242 | 391 | 639 | 234 (16.9%) | 17.6% | 11,137 | 2.1% |
| 0.125 | 200 | 0 | 130 | 125 | 112 (8.1%) | 7.2% | 5,689 | 2.0% |
| 0.0625 | 164 | 0 | 115 | 118 | 106 (7.6%) | 6.5% | 5,075 | 2.1% |
| 0.03125 | 145 | 0 | 110 | 107 | 86 (6.2%) | 5.5% | 4,957 | 1.7% |
| 0.015625 | 139 | 0 | 104 | 110 | 85 (6.1%) | 5.4% | 5,140 | 1.7% |

The weights go down to the lowest the thesis used in its own case studies. Each run takes one to four minutes.

**How to read it.** By the judge's own account the method worked: at weight 1.0 the grammar and the data together take 235,339 bits to write, against 375,815 for one rule per sentence. By the probe's measure it did not. The top row finds the most, 34.7%, and it does so by putting 1,110 of the 1,189 words in a class and marking 23,377 places. Section 3's first yardstick, every word a variable, finds 31.2% with 30,373 places. By kind the top row finds: cuisine 90.7%, city 57.0%, restaurant name 32.2%, title 24.7%, date 2.4%, time 1.4%. Set beside the share of each kind that is one word long (78%, 54%, 33%, 17%, 2%, 0%), that is the one-word values and little else.

In every row about 2% of the class places are values. No weight makes the method selective.

### 7.2 Why: a blind merge pays for itself

The published cost of writing a grammar charges every symbol log2(N + 1) bits, where N is the number of different units. One unit fewer therefore makes every symbol in the grammar a little cheaper. With all sentences in, the grammar has 28,545 symbols and 1,189 units, and one unit fewer saves 34.6 bits. Putting two words that each occur once into one class costs 3.0 bits of probability. So merging any two rare words gains 31.6 bits, whether or not they have anything to do with each other, and 511 of the 1,189 words occur once.

That is what 920 of the 1,295 merges at weight 1.0 are. The classes they make are bins of unrelated rare words. Marked values are rare words, so they land in the bins and are counted as found.

This is not a fault in the build. The same term is there in the thesis's example, and harmless: merging `a` with `b` in its final grammar gains 2.9 bits of description and loses 63.3 bits of probability, because each of the two is used 30 times. A grammar of real sentences is full of units used once. The paper's own remark on real text is that results were "mixed" in "preliminary experiments", which it puts down to sparse data.

### 7.3 With the blind merges left out

One switch, which is not in the published method and is there only to measure this: merge two units only if some two rules differ in just that place.

| Weight | Merges | Classes | Found, of 1,388 | Second half | Class places | Of those, a value |
|---|---|---|---|---|---|---|
| 1.0 | 428 | 162 | 258 (18.6%) | 15.8% | 19,135 | 1.3% |
| 0.5 | 309 | 155 | 196 (14.1%) | 11.1% | 14,003 | 1.4% |
| 0.25 | 247 | 149 | 165 (11.9%) | 10.4% | 10,647 | 1.5% |
| 0.125 and below | The same runs as in 7.1: there are no blind merges at those weights. | | | | | |

**Verdict: poor.** It finds 18.6%, about what one rule per sentence finds, and marks 19,135 places. The classes that account for most of those places are not classes of values. The most used holds the two marks that end a statement and three chunks (used 2,812 times), the next the question mark and three chunks (878), and the fourth is a class of fourteen words of agreement (730). That one is a real class, of a kind the data set does not mark. What this grammar learns is the fixed turns of a dialogue (thanking, agreeing, closing), because those are the sentences that recur whole.

### 7.4 One sentence at a time

The thesis's own way of running the method on more than a few samples: a sentence the grammar already derives only adds to the counts; any other becomes a new rule; then the search runs until no step gains.

| Weight | Merges | Of those, blind | Classes | Sentences the grammar derived before taking them in | Found as the sentence arrived | Second half | Class places | Of those, a value | Found at the end |
|---|---|---|---|---|---|---|---|---|---|
| 1.0, as published | 1,214 | 1,124 | 28 | 29.2% | 430 (31.0%) | 26.9% | 27,415 | 1.6% | 433 (31.2%) |
| 0.125 | 367 | 0 | 136 | 27.8% | 83 (6.0%) | 7.0% | 4,645 | 1.8% | 136 (9.8%) |

**Verdict: poor, and at weight 1.0 it is the first yardstick exactly.** All 1,189 words end in one of 28 classes, and it finds 433 values: the 31.2% that every word a variable finds, with the same 26.9% on the second half. Run this way the blind merges come first, while the grammar is small, and little else follows.

### 7.5 Everything side by side

| Method | Reads the sentences | Found, of 1,388 | Places marked as variable | Of those, a value | Verdict |
|---|---|---|---|---|---|
| Every word is a variable | not at all | 433 (31.2%) | 30,373 | 1.4% | Yardstick |
| A word that occurs at most 5 times | all, to count | 224 (16.1%) | 1,476 | 15.2% | Yardstick |
| A word that occurs at most 20 times | all, to count | 407 (29.3%) | 3,368 | 12.1% | Yardstick |
| Spell: one rule per sentence | one at a time | 224 (16.1%) | 4,011 | 5.6% | At the 5-times yardstick, marking nearly three times as much |
| Two words with a piece between them, seen twice | one at a time | 582 (41.9%) | 11,792 | 4.9% | Finds the most of anything that is not a yardstick; not selective |
| ADIOS, the paper's settings | all at once | 0 | 2,657 | 0.0% | Nothing |
| ADIOS, best of sixteen settings | all at once | 253 (18.2%) | 8,080 | 3.1% | Poor |
| Model merging, as published | all at once | 482 (34.7%) | 23,377 | 2.1% | Just above "every word" |
| Model merging, as published | one at a time | 430 (31.0%) | 27,415 | 1.6% | Is "every word" |
| Model merging, weight 0.125 | all at once | 112 (8.1%) | 5,689 | 2.0% | Poor |
| Model merging, no blind merges, weight 1.0 | all at once | 258 (18.6%) | 19,135 | 1.3% | Poor |

One more measurement from 26 Nov belongs beside this table, though it measures something else: cutting each sentence where the next word is uncertain makes 644 of the 1,388 values (46.4%) exactly one piece, against 19.1% for cuts placed at random at the same rate. It is the only result so far that is well above its yardstick for values of several words.

## 8. Why both methods fail in the same way

1. **Their evidence is two whole rules that differ in one place.** A rule here is a whole sentence. Two sentences that are the same but for one unit are rare: the 2,887 different sentences give 902 pairs of units to start from. Sentences that do recur whole are the fixed turns, and that is what both grammars end up describing.
2. **Their chunks follow frequency, and a value's edge is not where the frequent runs end.** At weight 1.0 no marked value is exactly a chunk. The chunks are the frequent openings and requests of the dialogues. In the made-up example of section 4, `to new` plus a class is what a learner of frequent runs finds, and `new york` is what is marked.
3. **For model merging, the cost of a symbol** (section 7.2). This one can be changed. The other two cannot be changed inside these methods.

What sections 3 and 7.5 show to work on these sentences is narrower and more local: how often a word occurs, which words stand next to a unit, and how uncertain the next word is.

## 9. Options, and what I would do next

| | Option | What it rests on | What is known | Cost |
|---|---|---|---|---|
| A | Stop here for model merging on sentences. Keep it for data where whole sequences recur with one part changed. | Sections 5 and 6: it is built, checked and runs on KATO. | It recovers small formal grammars. Its evidence is the same as Spell's and Drain's: sequences that differ in one place. | None. |
| B | Change the cost of a symbol so that fewer units is not a gain by itself: charge each unit by how often it is used. | de Marcken (1996); Tatti and Vreeken (2012). | Removes the blind merges (7.2). Leaves points 1 and 2 of section 8, so I expect something like section 7.3: about 19%. | Small. |
| C | **Classes from the words next to a unit, pooled over all sentences, with a published rule for when to stop merging.** Units are the pieces that entropy cuts give. | Brown and others (1992); the same Stolcke and Omohundro paper has this model as its second kind, with the same judge. Cutting: Jin and Tanaka-Ishii (2006), measured here on 26 Nov. | The two parts are each measured: the cut makes 46.4% of values one piece; the crudest neighbour rule finds 41.9%. Not measured: the two together with a stopping rule. | Medium. |
| D | Use the yardstick: a rare word is a variable. | Section 3. | 16% to 29% found, 12% to 15% of what is marked a value. One-word values only. | Small. It is a rule about frequency, not a learned rule. |

**What I would do: C, scored against the yardsticks of section 3 from the start, with D inside it** (a unit's count is one of the things a class is decided on). It is the direction the 26 Nov note called D, and both runs here point to it from the other side: the methods that ignore neighbours and learn from whole rules are the ones that fail.

**Two things I need from you.**

1. Go ahead with C, or a different direction?
2. Is the target right? Everything here is scored on six kinds of marked value in restaurant and film dialogues. If the rules you want from KATO are of another kind, such as the fixed turns of a dialogue that model merging does find, the measure should change before the method does.

## 10. Corrections and limits

1. **A correction to the 26 Nov note:** see section 6.
2. **A yardstick that was missing** from the earlier notes: section 3. No earlier figure changes.
3. **How the thesis was read.** Through a tool that returns an account of a page, not the page. Formulas and settings were asked for more than once and checked against each other and against the worked example, which would not come out right if they were wrong. Two readings are mine and are named in the head of `hpcrd/merging.py`: the cost of a symbol is taken as log2(N + 1) where the text has "log |N|+1" without brackets, and a run that stands twice in one rule adds that rule's count twice to the new chunk.
4. **Not stated in the thesis, chosen here:** how far best-first search looks ahead for grammars (two steps; the thesis used two to five for another kind of model), and how many grammars a beam holds in all (twice its width).
5. **The paper's formal-language samples were not available** (section 5.2).
6. **At full size the search is not complete.** A pair of units that would make two rules the same only by changing two or more places at once is scored as if it made none the same. The indexed search and the complete one took the same steps in every run where both were made (the tests' corpus; the first 60 and 150 sentences).
7. **One sentence at a time was run without looking ahead**, to keep it to minutes.
8. **ADIOS was run with a re-implementation** (section 4).
9. **The full set of sentences was not run on KATO.** The first 150 took 129 seconds through a KATO service, nearly all of it in single calls.
10. **Not built:** changing the cost of a symbol (option B), and anything of option C.

## 11. Where things are

| What | Where |
|---|---|
| Model merging, no KATO | `hpcrd/merging.py`, `hpcrd/chart.py` |
| Model merging with the grammar in a KATO node | `hpcrd/merging_on_kato.py` |
| The worked example and the formal languages | `experiments/formal_languages.py`, `experiments/results/formal_languages_2026-11-29.json` |
| ADIOS | `experiments/adios_reference.py`, `experiments/results/adios_reference_2026-11-29.json` |
| The dialogue sentences | `experiments/merging_probe.py`, `experiments/results/merging_probe_2026-11-29.json` |
| The runs on KATO | `experiments/results/merging_on_kato_*_2026-11-29.json` |
| The yardsticks | `experiments/yardsticks.py`, `experiments/results/yardsticks_2026-11-29.json` |
| Tests | `tests/test_merging.py`, `test_chart.py`, `test_formal_languages.py`, `test_merging_on_kato.py`, `test_adios_reference.py`, `test_merging_probe.py`, `test_yardsticks.py` |
| Pull request | [#5](https://github.com/sevakavakians/HPCRD_for_KATO/pull/5), a draft on top of #4 |

221 tests pass in-process; one of them needs the built ADIOS program and is skipped without it. The 46 that say the same of the in-process node and of a running KATO service pass through the service (KATO at `f32bac0`).

## 12. Sources

Read from the original unless marked.

- Stolcke, A., and Omohundro, S. (1994). Inducing probabilistic grammars by Bayesian model merging. ICGI-94. https://arxiv.org/abs/cmp-lg/9409010
- Stolcke, A. (1994). Bayesian learning of probabilistic language models. PhD thesis, University of California at Berkeley. Chapters 3 and 4. https://www1.icsi.berkeley.edu/ftp/pub/speech/stolcke/thesis.pdf
- Cook, C. M., Rosenfeld, A., and Aronson, A. R. (1976). Grammatical inference by hill climbing. Information Sciences 10, 59 to 80. https://doi.org/10.1016/0020-0255(76)90061-X . **Not read: could not be opened.** What is said of it here is what the thesis says.
- Solan, Z., Horn, D., Ruppin, E., and Edelman, S. (2005). Unsupervised learning of natural languages. PNAS 102(33), 11629 to 11634. https://pmc.ncbi.nlm.nih.gov/articles/PMC1187953
- `madios`, by Shaobo Hou, zlib licence. https://github.com/liesenf/madios , a fork of https://github.com/shaobohou/madios . Commit `acef9d7`. The code was read and built.
- Brown, P. F., Della Pietra, V. J., deSouza, P. V., Lai, J. C., and Mercer, R. L. (1992). Class-based n-gram models of natural language. Computational Linguistics 18(4), 467 to 480. https://aclanthology.org/J92-4003/ . **Abstract only.**
- de Marcken, C. (1996). Unsupervised language acquisition. PhD thesis, MIT. https://arxiv.org/abs/cmp-lg/9611002 . **Not read for this note;** named as where option B comes from.
- Tatti and Vreeken (2012), Jin and Tanaka-Ishii (2006), and the other sources of the 26 Nov note: see that note.
- The dialogue sentences: the Schema-Guided Dialogue data set (Rastogi and others 2020), CC BY-SA 4.0. https://github.com/google-research-datasets/dstc8-schema-guided-dialogue . Fetched at run time, kept out of the repository; results hold numbers only.
