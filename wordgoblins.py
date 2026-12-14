import pathlib
import pickle
import asyncio
import random
from timeit import default_timer as timer
import threading
from pathlib import Path
from array import array
from goblinlib import TokenDictionary, token_to_binary, binary_to_token, LITTLE

class WordGoblin():

    def __init__(self, text_str):
        self.corpus = text_str
        self.words = array("I")
        self.token_dict = TokenDictionary()
        self.token_map = {}  # word_id -> bytearray of 7-byte entries
        self._sampling_cache = {}
        self.cache = {"siblings": {}, "cache_hits": {}}
        self.word_distances = {}
        self.tokenize()

    def tokenize(self):
        words = self.get_words(self.corpus)
        self.words = array("I")
        self.token_map = {}
        for w in words:
            self.token_dict.add(w.encode("utf-8"))
        # First pass: collect all word IDs
        self.words = array("I", [self.token_dict.lookup(w.encode("utf-8")) for w in words])
        # Second pass: build token_map
        for i in range(len(self.words) - 1):
            cur_id = self.words[i]
            nxt_id = self.words[i + 1]
            buf = self.token_map.setdefault(cur_id, bytearray())
            buf += token_to_binary((0, nxt_id, 1), self.token_dict)
        # Dedup and sort by weight
        for t_id, buf in self.token_map.items():
            counts = {}
            for i in range(0, len(buf), 7):
                tgt = bytes(buf[i+1:i+4])
                counts[tgt] = counts.get(tgt, 0) + 1
            new_buf = bytearray()
            for tgt, w in sorted(counts.items(), key=lambda item: item[1], reverse=True):
                new_buf += b'\x00' + tgt + w.to_bytes(3, "little")
            self.token_map[t_id] = new_buf
        self.word_distances = self._rebuild_distances()

    def _rebuild_distances(self):
        """Rebuild word_distances dict from token_map for API compatibility."""
        distances = {}
        for cur_id, buf in self.token_map.items():
            word = self.token_dict.get(cur_id).decode("utf-8")
            distances[word] = {}
            for i in range(0, len(buf), 7):
                dist = buf[i]
                tgt_id = int.from_bytes(buf[i+1:i+4], LITTLE)
                weight = int.from_bytes(buf[i+4:i+7], LITTLE)
                tgt_word = self.token_dict.get(tgt_id).decode("utf-8")
                distances[word][(tgt_word, dist)] = weight
        return distances

    def get_words(self, text):
        whitespace = [" ", "\t", "\n", "\r"]
        for key in whitespace:
            text = text.replace(key, " ")
        return [w for w in text.split(" ") if w]

    def save(self, path, cache=False):
        data = self.get_model_data()
        with open(path, "wb") as f:
            pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
        if cache:
            _cache = self.cache.copy()
            _cache.pop("cache_hits", None)
            cache_path = str(path).removesuffix(".pickle") + ".cache.pickle"
            with open(cache_path, "wb") as f:
                pickle.dump(_cache, f, protocol=pickle.HIGHEST_PROTOCOL)

    def load(self, path):
        with open(path, "rb") as f:
            data = pickle.load(f)
        if not data:
            return False
        self.load_model_data(data)
        self.word_distances = self._rebuild_distances()
        return True

    def get_random_word(self):
        return random.choice(self.unique_words)

    def get_segment(self, word, window):
        if word not in self.word_distances:
            self.word_distances[word] = {}
        for distance, other_word in enumerate(window):
            key = (other_word, distance)
            self.word_distances[word][key] = self.word_distances[word].get(key, 0) + 1

    def get_word_data(self, word):
        return self.word_distances.get(word, {})

    def get_word_distances(self, words):
        """Legacy: rebuild from words list."""
        self.words = array("I", [self.token_dict.add(w.encode("utf-8")) for w in words])
        self._build_token_map()
        return self._rebuild_distances()

    def _build_token_map(self):
        for i in range(len(self.words) - 1):
            cur_id = self.words[i]
            nxt_id = self.words[i + 1]
            buf = self.token_map.setdefault(cur_id, bytearray())
            buf += token_to_binary((0, nxt_id, 1), self.token_dict)
        for t_id, buf in self.token_map.items():
            counts = {}
            for i in range(0, len(buf), 7):
                tgt = bytes(buf[i+1:i+4])
                counts[tgt] = counts.get(tgt, 0) + 1
            new_buf = bytearray()
            for tgt, w in sorted(counts.items(), key=lambda item: item[1], reverse=True):
                new_buf += b'\x00' + tgt + w.to_bytes(3, "little")
            self.token_map[t_id] = new_buf

    def combine_distances(self):
        combined = {}
        for word in self.word_distances:
            combined[word] = {}
            for pair in self.word_distances[word]:
                combined[word][pair[1]] = pair[0]
        return combined

    def get_nearby_words(self, word, max_distance=8):
        if word not in self.word_distances:
            self.word_distances[word] = {}
        distances = self.word_distances[word]
        return [
            (other_word, distance, weight)
            for (other_word, distance), weight in distances.items()
            if distance <= max_distance
        ]

    def get_next_word(self, word):
        if word not in self.word_distances:
            self.word_distances[word] = {}
            return random.choice(self.words) if self.words else "the"
        distances = self.word_distances[word]
        candidates = [
            other_word
            for (other_word, distance), weight in distances.items()
            if distance == 1
        ]
        if not candidates:
            return random.choice(self.unique_words) if self.unique_words else "the"
        return random.choice(candidates)

    def get_buffer_words(self, buffer):
        for word in buffer:
            nearby = [x for x in self.get_nearby_words(word) if x[0].strip()]
            for other_word, distance, weight in nearby:
                if other_word in buffer:
                    nearby = self.get_nearby_words(other_word)
                    yield random.choice(nearby)[0]
                else:
                    yield other_word

    def get_model_data(self):
        return {
            "corpus": self.corpus,
            "words": self.words,
            "token_dict": self.token_dict,
            "token_map": self.token_map,
        }

    def load_model_data(self, data):
        self.corpus = data["corpus"]
        self.words = data["words"]
        self.token_dict = data["token_dict"]
        self.token_map = data["token_map"]

    def combine_with(self, other, multiplier=1.0):
        """Merge other's token_map into self using binary format."""
        id_map = {
            oid: self.token_dict.add(tb)
            for tb, oid in other.token_dict.items()
        }
        self.words = array("I", [id_map[wid] for wid in other.words]) + self.words
        self.corpus = other.corpus + self.corpus
        for other_cur_id, other_buf in other.token_map.items():
            cur_id = id_map[other_cur_id]
            buf = self.token_map.setdefault(cur_id, bytearray())
            existing = {}
            for i in range(0, len(buf), 7):
                key = (buf[i], bytes(buf[i+1:i+4]))
                existing[key] = (i, int.from_bytes(buf[i+4:i+7], "little"))
            for i in range(0, len(other_buf), 7):
                dist = other_buf[i]
                target = int.from_bytes(other_buf[i+1:i+4], "little")
                weight = int.from_bytes(other_buf[i+4:i+7], "little")
                new_target_b = id_map[target].to_bytes(3, "little")
                scaled_weight = round(weight * multiplier)
                key = (dist, new_target_b)
                if key in existing:
                    idx, old_w = existing[key]
                    buf[idx] = dist
                    buf[idx+1:idx+4] = new_target_b
                    buf[idx+4:idx+7] = (old_w + scaled_weight).to_bytes(3, "little")
                else:
                    buf += token_to_binary((dist, id_map[target], scaled_weight), self.token_dict)
        self.word_distances = self._rebuild_distances()

    def generate_random_sentence(self, starting_word="the", length=16, sep=" "):
        sentence = [starting_word]
        word = starting_word
        for i in range(length):
            candidates = self.sampling_cache.get(word)
            if not candidates:
                break
            words, weights = candidates
            word = random.choices(words, weights=weights, k=1)[0]
            sentence.append(word)
            if word.endswith(".") or word == ".":
                break
        while not (word.endswith(".") or word == "."):
            word = self.get_next_word(word)
            sentence.append(word)
            if len(sentence) > length * 4:
                break
        return sep.join(sentence)

    def build_sampling_cache(self):
        self._sampling_cache = {}
        for word, associations in self.word_distances.items():
            candidates = [
                (other_word, weight)
                for (other_word, distance), weight in associations.items()
                if distance < 1
            ]
            if candidates:
                words, weights = zip(*candidates)
                self._sampling_cache[word] = (words, weights)

    @property
    def unique_words(self):
        return list(self.word_distances.keys())

    @property
    def sampling_cache(self):
        if not self._sampling_cache:
            self.build_sampling_cache()
        return self._sampling_cache


def chunk_text(text, chunk_size):
    while text:
        index = str(text[chunk_size:]).index(". ")
        if index == -1:
            index = 0
        yield text[:index + chunk_size]
        text = text[index + chunk_size:]
    return


def threaded_gen(text):
    def thread_goblin(text):
        return WordGoblin(text)
    threads = []
    chunk_size = len(text) // 8
    for t in chunk_text(text, chunk_size):
        threads.append(threading.Thread(target=thread_goblin, args=(t,)))
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def main(path):
    from pprint import pprint
    picklefile = pathlib.Path(path).with_suffix(".bin.pickle")
    if picklefile.is_file():
        wg = WordGoblin("")
        wg.load(picklefile)
        wg.build_sampling_cache()
    else:
        with open(path) as f:
            text = f.read()
        wg = WordGoblin(text)
        wg.save(picklefile)
    print("-" * 80)
    start = timer()
    for j in range(3):
        print("-" * 80)
        for i in range(10):
            print(wg.generate_random_sentence(random.choice(wg.unique_words)))
    stop = timer()
    print(f"Time taken: {stop - start}")
    print("Words:", sys.getsizeof(wg.words))


if __name__ == "__main__":
    import sys
    import argparse
    parser = argparse.ArgumentParser(description="A word goblin")
    parser.add_argument("text_file", help="The text file or path to read")
    args = parser.parse_args()
    path = pathlib.Path(args.text_file)
    main(path)
