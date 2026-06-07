# How to Use the `arda` Library

`arda` is a Python library for Tolkien-related data processing. It provides tools to handle Middle-earth dates and chronology, as well as Elvish word syllabification and pronunciation analysis.

This guide provides a comprehensive reference on how to import, configure, and use the library's features in your Python projects.

---

## Installation & Setup

If you are developing inside the workspace, the dependencies are managed in the root `Pipfile`. You can activate the environment and install dependencies using:

```bash
pipenv install --dev
```

If you are installing it as a package locally, you can use:

```bash
pip install -e .
```

---

## 1. Dates and Chronology (`arda.dates`)

The `arda.dates` module handles year representations, age-to-age conversions, durations, and Shire Calendar dates.

### Managing Years and Ages (`Year`)
The `Year` class abstracts years from different Ages of Middle-earth by converting them to an absolute **"Sun Year"** starting at the beginning of the First Age.

#### Importing and Constructing Years
You can construct a `Year` relative to any Age of Middle-earth using its class methods:

```python
from arda.dates import Year

# Constructing years from different Ages
y_fa = Year.FA(532)   # First Age 532
y_sa = Year.SA(3209)  # Second Age 3209
y_ta = Year.TA(2931)  # Third Age 2931
y_sr = Year.SR(1419)  # Shire Reckoning 1419
y_foa = Year.FoA(120) # Fourth Age 120
```

#### Comparing Years
Since all years are converted to a standard Sun Year baseline, you can compare years across different ages directly:

```python
# Third Age 3019 is exactly equivalent to Shire Reckoning 1419
print(Year.TA(3019) == Year.SR(1419))  # True
```

#### Performing Calculations (`YearDelta`)
Subtracting two `Year` instances returns a `YearDelta` representing the duration between them in years. You can also add or subtract a `YearDelta` to/from a `Year`.

```python
from arda.dates import Year, YearDelta

isildur_born = Year.SA(3209)
isildur_killed = Year.TA(2)

# Calculate duration/lifespan
span = isildur_killed - isildur_born
print(span)  # YearDelta(234)

# Calculate a future year
new_year = isildur_born + YearDelta(100)
print(new_year)  # S.A. 3309
```

---

## 2. The Shire Calendar (`ShireDate`)

The `ShireDate` class represents dates in the Shire Calendar, which consists of 12 months of 30 days each, plus several special holidays outside of the standard months.

### Converting from Absolute Day of the Year
You can generate a `ShireDate` using an absolute day index (1 to 365, or 366 in leap years) using `from_day()`:

```python
from arda.dates import ShireDate

# Standard year dates
print(ShireDate.from_day(1))    # "2 Yule" (First day of the year)
print(ShireDate.from_day(50))   # "19 Solmath"
print(ShireDate.from_day(183))  # "Mid-year's Day" (Outside standard months)
print(ShireDate.from_day(365))  # "1 Yule" (Last day of the year)

# Leap year dates (using leap=True)
print(ShireDate.from_day(184, leap=True))  # "Overlithe" (Extra leap holiday)
print(ShireDate.from_day(185, leap=True))  # "2 Lithe"
```

### Converting to Absolute Day of the Year
You can convert a `ShireDate` instance back to an absolute day of the year using `to_day()`:

```python
date = ShireDate(19, 2)  # 19 Solmath (Month 2 is Solmath)
print(date.to_day())     # 50

date_overlithe = ShireDate(0, ShireDate.OVERLITHE, leap=True)
print(date_overlithe.to_day(leap=True))  # 184
```

---

## 3. Pronunciation and Syllabification (`arda.pron`)

The `arda.pron` module breaks Elvish words down into syllables and calculates word stress.

### Basic Usage
The primary function is `syllabify()`, which returns a list of syllables for a word, with the stressed syllable capitalized. You can use `display_word()` to print this in a standard dot-separated format.

```python
from arda.pron import syllabify, display_word

word = "Isildur"
syllables = syllabify(word)
print(syllables)  # ['i', 'SIL', 'dur']

# Display dot-separated
print(display_word(syllables))  # "i.SIL.dur"
```

### Testing Syllables Proactively
The state machine can be run in debug mode to trace how syllables are evaluated from right to left:

```python
syllabify("Aragorn", debug=True)
```

### Utility Character Checkers
The module also exposes several lower-level functions to inspect Elvish phonetics:

```python
from arda.pron import is_vowel, is_short_vowel, is_diphthong

print(is_vowel("ë"))        # True (handles diaeresis)
print(is_short_vowel("á"))  # False (acute accent denotes a long vowel)
print(is_diphthong("ae"))   # True (Sindarin diphthong)
```
