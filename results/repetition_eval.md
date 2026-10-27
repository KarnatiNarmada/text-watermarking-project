## Repetition analysis (evaluation set)

### 1. Artificial example (labeled; not a real passage)

| Text | Total words | Distinct words | Score |
|---|---|---|---|
| "the" x 1000 | 1000 | 1 | 1 |
| "book" x 1000 | 1000 | 1 | 1 |
| "garden" x 1000 | 1000 | 1 | 1 |

Repeating one word gives a score of exactly 0 or 1: 1,000 occurrences reflect a single color assignment.

### 2. Most repetitive passage: u271 (The Wealth of Nations, long)

Total words 254, distinct words 91 (ratio 0.36).

- Score counting every occurrence (the detector's rule): **0.630**
- Score counting each distinct word once: **0.516**
- The 10 most repeated words make up 49% of the passage.

| Word | Occurrences | Color |
|---|---|---|
| the | 42 | green |
| of | 27 | green |
| that | 9 | red |
| price | 8 | red |
| to | 8 | red |
| profits | 7 | green |
| in | 6 | green |
| and | 6 | red |
| wages | 6 | red |
| must | 5 | red |

### 3. Most frequent words across all 300 unmarked passages

The 20 most frequent words make up 32% of all words. Green ones among them account for 19% of all words (an even split would give 16%).

| Word | Share of all words | Color |
|---|---|---|
| the | 5.4% | green |
| and | 3.3% | red |
| of | 2.8% | green |
| to | 2.7% | red |
| a | 2.2% | green |
| i | 2.1% | red |
| in | 1.7% | green |
| it | 1.3% | green |
| he | 1.3% | green |
| that | 1.2% | red |
| was | 1.2% | red |
| you | 1.1% | red |
| his | 1.0% | green |
| with | 0.8% | green |
| as | 0.8% | green |
| for | 0.8% | red |
| had | 0.8% | green |
| not | 0.8% | green |
| my | 0.7% | green |
| but | 0.7% | red |

Because each frequent word has one fixed color in every passage, a few words shift all passages' scores in the same direction, and passages behave as if they had far fewer independent words than their length suggests. This widens the spread of unmarked scores and explains why the median is not exactly 0.50.
