"""Timed text supplied by the user. Times are absolute seconds within the source audio."""
from bisect import bisect_right
from math import isfinite

def normalize_lyrics(lines):
    result=[]
    for line in lines:
        t=float(line["time"])
        if not isfinite(t) or t < 0 or t > 900:raise ValueError("Marca temporal de letra inválida.")
        result.append({"time":round(t,3),"text":str(line["text"]).strip()[:220]})
    return sorted(result,key=lambda x:x["time"])

def active_lyric(lines,second):
    if not lines:return ""
    i=bisect_right([line["time"] for line in lines],second)-1
    return lines[i]["text"] if i>=0 else ""
