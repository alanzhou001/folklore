# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a folklore research project focused on scraping, parsing, and translating motif data from the Berezkin folklore database (https://www.ruthenia.ru/folklore/berezkin/). The project consists of three main phases:

1. **Web scraping**: Download HTML pages containing folklore motifs
2. **Database processing**: Parse HTML files and store structured data in SQLite
3. **Translation**: Translate Russian text to other languages using DeepL API

## Project Structure

- `src/`: Main source code
  - `core/`: Core business logic modules
    - `scraper.py`: Web scraping functionality
    - `database.py`: Database operations and HTML parsing
    - `translator.py`: Translation logic (future implementation)
  - `utils/`: Utility modules
    - `config.py`: Configuration management
    - `email_notifier.py`: Email notification utility
  - `analysis/`: Analysis tools
    - `log_analyzer.py`: Log analysis functionality
- `scripts/`: Executable scripts
  - `spider.py`: Web scraper entry point
  - `process_database.py`: Database processing entry point
- `data/`: Data directory
  - `downloads/`: Downloaded HTML files
  - `folklore.db`: Main SQLite database
  - `source_urls.txt`: URL list
- `logs/`: All log files
- `notebook/`: Translation tools and analysis notebooks
  - `brk_trans.py`: DeepL translation script
  - `berezkin.ipynb`: Jupyter notebook for data analysis

## Database Schema

The SQLite database contains these main tables:
- `motifs`: Core motif information (ID, title, summary, reference codes)
- `areas`: Geographic regions 
- `ethnic_groups`: Cultural/ethnic groups
- `sources`: Literature citations
- `variants`: Specific motif variants with narrative text
- `variant_sources`: Links variants to their sources

## Common Commands

```bash
# Install dependencies
uv sync

# Run commands using main entry point
uv run main.py scrape                    # Run web scraper
uv run main.py scrape --retry-failed     # Retry failed downloads
uv run main.py process                   # Process HTML files into database
uv run main.py analyze                   # Analyze translation logs

# Run individual scripts
uv run scripts/spider.py
uv run scripts/process_database.py

# Run translation (requires DeepL API keys)
uv run notebook/brk_trans.py

# Using installed entry points (after uv sync)
folklore scrape
folklore process
folklore analyze
```

## Development Notes

- The project uses `uv` as the package manager
- All scripts include Chinese comments and output messages
- Progress tracking is implemented with JSON files for resumable operations
- Error logging is comprehensive with dedicated log files
- Email notifications are configured for long-running processes
- The translation script includes API key rotation and quota management

## File Processing Workflow

1. Place URL list in `data/source_urls.txt`
2. Run `uv run main.py scrape` to download HTML pages to `data/downloads/`
3. Run `uv run main.py process` to parse HTML and populate SQLite database
4. Use `uv run notebook/brk_trans.py` to translate content (requires API keys)
5. Run `uv run main.py analyze` to analyze translation logs

## Important Considerations

- The translation script contains hardcoded DeepL API keys and email credentials - these should be moved to environment variables in production
- All progress is tracked to allow resuming interrupted operations
- The HTML parser is specifically tailored to the structure of Berezkin folklore pages