import re
date_pattern = re.compile(r"^[\dOo]{1,2}[/\s-]+([A-Za-z]{3}|\d{2})", re.IGNORECASE)
print("Testing 'O5 Mar':", bool(date_pattern.search("O5 Mar")))
print("Testing 'O5 Mar 2025':", bool(date_pattern.search("O5 Mar 2025")))
print("Testing '08 Mar 2025':", bool(date_pattern.search("08 Mar 2025")))
