"""Share and compress intermediate files, preserving their exact bytes."""

import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import tempfile
from zipfile import BadZipFile, ZipFile
import zlib


CHUNK_SIZE = 8 * 1024 * 1024
ZIP_HEADER = struct.Struct("<4s22xHH")
DIGEST = re.compile(r"[0-9a-f]{64}")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")


def local(project, path):
    target = Path(os.path.abspath(project / path))
    if not target.is_relative_to(project):
        raise ValueError(f"Path is outside the project: {path}")
    component = target
    while component != project:
        if component.is_symlink():
            raise ValueError(f"Symlinks are not supported by the cache: {component}")
        component = component.parent
    return target


def json_bytes(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode() + b"\n"


def fingerprint(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def stable_input(path):
    original = path.stat()
    if not stat.S_ISREG(original.st_mode):
        raise ValueError(f"Expected a regular file: {path}")
    with path.open("rb") as stream:
        path_state = fingerprint(original)
        opened = os.fstat(stream.fileno())
        handle_state = fingerprint(opened)
        # On Windows stat and fstat can give ctime different meanings.
        # Match the other fields at open, then track each result independently.
        if handle_state[:-1] != path_state[:-1]:
            raise ValueError(f"Input changed while opening: {path}")
        try:
            yield stream, opened.st_size
        finally:
            if fingerprint(path.stat()) != path_state or fingerprint(os.fstat(stream.fileno())) != handle_state:
                raise ValueError(f"Input changed while reading: {path}")


@contextmanager
def staged_file(target):
    """Stage in the destination directory and install with an exclusive hard link."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".pending-", delete=False) as stream:
        pending = Path(stream.name)
        try:
            yield stream
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            os.link(pending, target)
        finally:
            stream.close()
            pending.unlink()


def npz_boundaries(stream, size):
    """Separate raw member payloads from ZIP metadata without extracting anything."""
    points = {0, size}
    with ZipFile(stream) as archive:
        for member in archive.infolist():
            stream.seek(member.header_offset)
            header = stream.read(ZIP_HEADER.size)
            if len(header) != ZIP_HEADER.size:
                raise ValueError("NPZ local header is truncated")
            signature, name_length, extra_length = ZIP_HEADER.unpack(header)
            start = member.header_offset + ZIP_HEADER.size + name_length + extra_length
            end = start + member.compress_size
            if signature != b"PK\x03\x04" or not 0 <= start <= end <= size:
                raise ValueError("Invalid NPZ member bounds")
            points.update((start, end))
    return sorted(points)


def file_chunks(stream, size, npz):
    boundaries = npz_boundaries(stream, size) if npz else (0, size)
    for start, end in zip(boundaries, boundaries[1:]):
        stream.seek(start)
        while start < end:
            length = min(CHUNK_SIZE, end - start)
            block = stream.read(length)
            if len(block) != length:
                raise ValueError("Input ended while reading a chunk")
            yield block
            start += length


def recipe_key(project, spec_path):
    spec_path = local(project, spec_path)
    with stable_input(spec_path) as (stream, _):
        spec = json.load(stream)
    if not isinstance(spec, dict) or set(spec) != {"inputs", "parameters", "environment"}:
        raise ValueError("Recipe requires inputs, parameters and environment")
    inputs = spec["inputs"]
    if (
        not isinstance(inputs, list)
        or not inputs
        or any(not isinstance(path, str) or not path for path in inputs)
    ):
        raise ValueError("Recipe inputs must list the files that determine the result")
    if not isinstance(spec["parameters"], dict) or not isinstance(spec["environment"], dict) or not spec["environment"]:
        raise ValueError("Recipe requires parameter and environment objects")
    sources = []
    seen = set()
    for name in inputs:
        if Path(name).is_absolute():
            raise ValueError(f"Use a recipe input relative to the project: {name}")
        path = local(project, name)
        relative = path.relative_to(project).as_posix()
        if relative in seen:
            raise ValueError(f"Duplicate recipe input: {name}")
        seen.add(relative)
        checksum = hashlib.sha256()
        with stable_input(path) as (stream, _):
            for block in iter(lambda: stream.read(CHUNK_SIZE), b""):
                checksum.update(block)
        sources.append([relative, checksum.hexdigest()])
    spec["inputs"] = sources
    return hashlib.sha256(json_bytes(spec)).hexdigest()


class Cache:
    def __init__(self, project, directory):
        self.project = project
        self.root = local(project, directory)

    def manifest_path(self, name):
        if not NAME.fullmatch(name):
            raise ValueError("Invalid entry name")
        return local(self.root, Path("entries") / f"{name}.json")

    def object_path(self, digest):
        if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
            raise ValueError("Invalid object digest")
        return local(self.root, Path("objects") / digest[:2] / digest)

    def read_chunk(self, digest, size):
        if type(size) is not int or not 0 < size <= CHUNK_SIZE:
            raise ValueError("Invalid chunk length")
        with self.object_path(digest).open("rb") as stream:
            encoded = stream.read(size + 2)
        encoding, payload = encoded[:1], encoded[1:]
        if encoding == b"z" and len(payload) < size:
            decoder = zlib.decompressobj()
            block = decoder.decompress(payload, size + 1)
            if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                raise ValueError(f"Invalid compressed chunk: {digest}")
        elif encoding == b"r":
            block = payload
        else:
            raise ValueError(f"Invalid chunk encoding: {digest}")
        if len(block) != size or hashlib.sha256(block).hexdigest() != digest:
            raise ValueError(f"Chunk verification failed: {digest}")
        return block

    def put_chunk(self, digest, block):
        target = self.object_path(digest)
        if not target.exists():
            packed = zlib.compress(block, level=1)
            encoded = b"z" + packed if len(packed) < len(block) else b"r" + block
            try:
                with staged_file(target) as stream:
                    stream.write(encoded)
                return len(encoded)
            except FileExistsError:
                pass  # Another writer published the same address while we were staging.
        self.read_chunk(digest, len(block))
        return 0

    def put(self, name, path, recipe=None, expected_key=None):
        if (recipe is None) != (expected_key is None):
            raise ValueError("Supply both --recipe and the --expected-key from before computation")
        if recipe is not None and recipe_key(self.project, recipe) != expected_key:
            raise ValueError("Recipe changed since computation started")
        entry = self.manifest_path(name)
        source = local(self.project, path)
        checksum = hashlib.sha256()
        chunks = []
        written = 0
        with stable_input(source) as (stream, size):
            for block in file_chunks(stream, size, source.suffix.lower() == ".npz"):
                checksum.update(block)
                digest = hashlib.sha256(block).hexdigest()
                written += self.put_chunk(digest, block)
                chunks.append([digest, len(block)])
        if recipe is not None and recipe_key(self.project, recipe) != expected_key:
            raise ValueError("Recipe changed while storing the result")
        manifest = dict(format=1, size=size, sha256=checksum.hexdigest(), chunks=chunks, recipe=expected_key)
        encoded = json_bytes(manifest)
        try:
            with staged_file(entry) as stream:
                stream.write(encoded)
        except FileExistsError:
            if encoded != entry.read_bytes():
                raise ValueError(f"Entry already stores different data: {name}") from None
        return dict(logical_bytes=size, new_object_bytes=written, chunks=len(chunks), sha256=manifest["sha256"])

    def read_manifest(self, name, recipe):
        manifest = json.loads(self.manifest_path(name).read_bytes())
        if (
            not isinstance(manifest, dict)
            or manifest.get("format") != 1
            or type(manifest.get("size")) is not int
            or manifest["size"] < 0
            or not isinstance(manifest.get("chunks"), list)
            or not isinstance(manifest.get("sha256"), str)
            or not DIGEST.fullmatch(manifest["sha256"])
        ):
            raise ValueError("Invalid cache manifest")
        self.check_recipe(manifest, recipe)
        return manifest

    def check_recipe(self, manifest, recipe):
        expected_key = manifest.get("recipe")
        if recipe is None:
            if expected_key is not None:
                raise ValueError("Supply --recipe to verify or restore this entry")
            return
        if expected_key != recipe_key(self.project, recipe):
            raise ValueError("Cache miss: recipe does not match current inputs and execution conditions")

    def restore(self, name, path, recipe=None):
        target = local(self.project, path)
        if target.is_relative_to(self.root):
            raise ValueError("Restore outside the cache directory")
        if target.exists():
            raise FileExistsError(f"Restore target already exists: {target}")
        manifest = self.read_manifest(name, recipe)
        with staged_file(target) as output:
            result = self.read(manifest, output)
            self.check_recipe(manifest, recipe)
        return result

    def read(self, manifest, output=None):
        checksum = hashlib.sha256()
        size = 0
        for chunk in manifest["chunks"]:
            if not isinstance(chunk, list) or len(chunk) != 2:
                raise ValueError("Invalid chunk reference")
            block = self.read_chunk(*chunk)
            checksum.update(block)
            size += len(block)
            if size > manifest["size"]:
                raise ValueError("Restored data exceeds expected length")
            if output is not None:
                output.write(block)
        if size != manifest["size"] or checksum.hexdigest() != manifest["sha256"]:
            raise ValueError("Restored file did not match the original")
        return dict(logical_bytes=size, sha256=checksum.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="Active project root")
    parser.add_argument("--store", type=Path, default=Path("work/cache/lossless"), help="Cache inside the project")
    actions = parser.add_subparsers(dest="action", required=True)
    put = actions.add_parser("put", help="Store an intermediate file without changing it")
    put.add_argument("name")
    put.add_argument("file", type=Path)
    put.add_argument("--recipe", type=Path)
    put.add_argument("--expected-key")
    verify = actions.add_parser("verify", help="Verify all referenced chunks and the original file hash")
    verify.add_argument("name")
    verify.add_argument("--recipe", type=Path)
    restore = actions.add_parser("restore", help="Restore the exact original file at a new path")
    restore.add_argument("name")
    restore.add_argument("file", type=Path)
    restore.add_argument("--recipe", type=Path)
    key = actions.add_parser("recipe-key", help="Fingerprint the inputs and declared execution conditions")
    key.add_argument("recipe", type=Path)
    args = parser.parse_args()
    try:
        project = args.project.resolve(strict=True)
        cache = Cache(project, args.store)
        if args.action == "recipe-key":
            print(recipe_key(project, args.recipe))
            return
        if args.action == "put":
            result = cache.put(args.name, args.file, args.recipe, args.expected_key)
        elif args.action == "restore":
            result = cache.restore(args.name, args.file, args.recipe)
        else:
            manifest = cache.read_manifest(args.name, args.recipe)
            result = cache.read(manifest)
            cache.check_recipe(manifest, args.recipe)
        print(json.dumps(result, sort_keys=True))
    except (OSError, ValueError, BadZipFile, zlib.error) as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
