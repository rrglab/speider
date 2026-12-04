"""Public-source signal collection."""
from .adapters import BaseAdapter, RSSNewsAdapter, TEDTenderAdapter, HTTPJsonAdapter
from .signal import Provenance, SignalRecord
