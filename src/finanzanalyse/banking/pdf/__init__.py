"""PDF statements of the Sparkasse (giro statements, loan annual statements): text extraction
with positions, layout detection, one parser per layout, the balance check, the importer.
Kept light: nothing is imported here (pdfplumber is loaded only when a PDF is read)."""
