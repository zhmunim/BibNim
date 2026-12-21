"""bibnim: clean, merge and analyse bibliographic data for bibliometric and systematic reviews."""

from . import colab, datasets
from .clean import clean_corpus, load_thesaurus, suggest_synonyms
from .dedup import apply_review_decisions, deduplicate
from .io import read_file, read_files, search_openalex, write_ris
from .models import Corpus, Record
from .pipeline import prepare
from .review import Review

__version__ = "0.1.0"

__all__ = [
    "Corpus", "Record", "Review", "read_file", "read_files", "search_openalex", "write_ris",
    "clean_corpus", "load_thesaurus", "suggest_synonyms", "deduplicate", "apply_review_decisions",
    "prepare", "colab", "datasets", "__version__",
]
