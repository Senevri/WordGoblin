# Base Layer Tokenizer

A simple tokenizer for hierarchical composition, implemented at the base layer of the system.

## Overview

This project provides a `BaseTokenizer` class that discovers unique substrings (tokens) from a given text up to a specified maximum length. It also includes utilities for inferring occurrences of tokens within larger tokens.

## Features

- **Token Discovery**: Finds all unique tokens (substrings) in the input text up to `max_token_length`.
- **Token Comparison**: Checks if one token contains another as a substring.
- **Occurrence Inference**: Given a token's occurrence offset in the corpus, finds all relative offsets where a given token occurs inside it.

## Installation

No external dependencies required. Python 3.6+.

## Usage

```python
from baselayer import BaseTokenizer

# Create a tokenizer for the text "hello" with max token length 3
tokenizer = BaseTokenizer(text="hello", max_token_length=3)
tokens = tokenizer.discover()
print(tokens)  # list of Token objects

# Find token for a specific content
token = tokenizer.get_token_for_content(b"ell")
```

## Classes

### `Token`

Represents a token with:
- `id`: Unique identifier.
- `content`: Exact byte content (UTF-8 encoded).

### `BaseTokenizer`

Main class for discovering tokens.

### `CorpusState`

Statistics about processed corpus:
- `original_size_bytes`: Size of original input in bytes.
- `unique_tokens_count`: Number of unique tokens discovered.

## Testing

Run tests with:

```bash
python -m unittest tests.test_base_tokenizer
```

## Benchmarking

Measure performance by timing token discovery and occurrence inference on large texts. Use `time` module or profiling tools.
