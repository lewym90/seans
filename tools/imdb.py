#!/usr/bin/env python3
"""Seans – oceny IMDb.

Pobiera publiczny zbiór ocen IMDb (title.ratings.tsv.gz, do użytku prywatnego i niekomercyjnego),
zostawia tytuły z co najmniej 200 głosami i dzieli je na 100 małych plików według dwóch
ostatnich cyfr identyfikatora, żeby aplikacja pobierała tylko jeden mały plik naraz.

Użycie:  python3 tools/imdb.py OUT_DIR
"""
import gzip, json, os, sys, urllib.request

SRC = "https://datasets.imdbws.com/title.ratings.tsv.gz"
MIN_VOTES = 200

def main():
    out = os.path.join(sys.argv[1] if len(sys.argv) > 1 else "out", "imdb")
    os.makedirs(out, exist_ok=True)
    req = urllib.request.Request(SRC, headers={"User-Agent": "Seans/1.0 (+https://github.com/lewym90/seans)"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = gzip.decompress(r.read()).decode("utf-8")
    shards = {f"{i:02d}": {} for i in range(100)}
    n = 0
    for line in data.splitlines()[1:]:
        tid, rating, votes = line.split("\t")
        if int(votes) < MIN_VOTES: continue
        shards[tid[-2:]][tid] = [float(rating), int(votes)]
        n += 1
    for k, v in shards.items():
        with open(os.path.join(out, k + ".json"), "w") as fh:
            json.dump(v, fh, separators=(",", ":"))
    print("IMDb:", n, "tytułów")

if __name__ == "__main__":
    main()
