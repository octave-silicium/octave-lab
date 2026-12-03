"""Native work query normalization and bounds; unchanged v1 semantics."""
import unicodedata

def norm(s):return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c))
def bounded(q,limit,offset):
    if not isinstance(q,str) or len(q)>160 or type(limit)!=int or not 1<=limit<=100 or type(offset)!=int or not 0<=offset<=20000:raise ValueError("QUERY")
