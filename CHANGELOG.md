# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

For visual categorization of changes emojis are used in accordance with [gitmoji](https://gitmoji.dev).

## [1.1.2] 

### 🐛 Fixed
- Parsing books without publication year.
- Paid chapter raises exception.
- Images without sources.
- Text extraction from paragraphs with images.
- Domain in relative images URI.

## [1.1.1] - 2026-12-13

### ✨ Added
- Determine AI chapters on branches building step.

### 🔥 Removed
- Manifest.

### 🐛 Fixed
- Ordered and unordered lists parsing.
- Footnotes parsing from `<span>` tags.
- Spacing characters in attributes values.
- Chapter name extraction from first paragraph.
- Images parsing from `<figure>` HTML tag.
- Chapters numbering for Japan books.

## [1.1.0] - 2026-12-06

### ✨ Added
- Amending signals.
- Genres and tags getters.
- Parser distributed as package.
- Chapter header parsing.
- Used Melon HTML elements.
- Paid chapters support.
- Check for AI.
