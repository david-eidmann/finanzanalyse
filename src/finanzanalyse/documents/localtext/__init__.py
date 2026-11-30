"""Text of documents the API does not read itself, extracted on this machine with the standard
library: office files (docx, xlsx, pptx, OpenDocument, the old binary doc/xls/ppt), csv, html, xml,
ics, pkpass, mail conversations (.mailtext, documents/mailtext). LocalTextReaders.read(path) -> ExtractedText is the one entry point; which extension
has which reader says documents/filetypes (FileTypes). Nothing here calls the API or the network,
and nothing is written. Kept light: nothing is imported here."""
