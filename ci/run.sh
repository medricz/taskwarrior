#!/bin/bash
# Build develop and two fixes in one tree, run the whole test suite on each, then compare them.
set -euo pipefail
cd "$(dirname "$0")/.."
export CARGO_INCREMENTAL=0 PYTHONUTF8=1
unset TASKRC TASKDATA || true
windows=; exe=; [ "${OS:-}" = Windows_NT ] && { windows=1; exe=.exe; }
git config --global --add safe.directory '*'
if [ -n "$windows" ]; then
  # The open pull requests for Windows, at fixed commits.
  U=https://github.com/GothenburgBitFactory
  git fetch -q --unshallow origin || true
  git fetch -q $U/taskwarrior.git 9d1d251bb6ba038d4f3ccf715266ce1a2ae1075b b8a85a266d94c99a91770e5267fbed2bb16050e4
  for c in 9d1d251bb6ba038d4f3ccf715266ce1a2ae1075b b8a85a266d94c99a91770e5267fbed2bb16050e4; do
    git -c user.name=ci -c user.email=ci@localhost merge -q --no-edit "$c"
  done
  git -C src/libshared fetch -q $U/libshared.git 60d6803f4660cb0bb9ecce3b55474e75acde9b00
  git -C src/libshared checkout -q FETCH_HEAD
fi
sysinfo() { uname -a; cmake --version | head -1; rustc --version; python3 --version; c++ --version | head -1; }
sysinfo
mkdir -p out
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Debug > out/configure.txt 2>&1 || { tail -40 out/configure.txt; exit 1; }
for v in develop tags time; do
  echo "=== $v"
  git checkout -q -- src test
  [ $v = develop ] || git apply "ci/$v.patch"
  while read -r name blob file; do
    [ "$name" = $v ] || continue
    now=$(git hash-object "$file")
    if [ "$now" = "$blob" ]; then echo "same file as the commit: $file"; else echo "differs from the commit: $file"; [ -n "$windows" ] && [ "$file" = src/Task.cpp ] || exit 1; fi
  done < ci/blobs
  s=$SECONDS
  cmake --build build --target test_runner --target task_executable > out/build-$v.txt 2>&1 || { echo "BUILD FAILED"; grep -n -i -A8 "error" out/build-$v.txt | head -80; tail -30 out/build-$v.txt; exit 1; }
  echo "built in $((SECONDS - s)) s"; grep -n "warning" out/build-$v.txt | grep "src/Task.cpp\|ColTypeDate" | head || true
  cp build/src/task$exe out/task-$v$exe
  s=$SECONDS
  ctest --test-dir build -j 4 --timeout 600 --output-on-failure > out/ctest-$v.txt 2>&1 || true
  echo "suite in $((SECONDS - s)) s"; grep -A30 "tests passed" out/ctest-$v.txt || tail -20 out/ctest-$v.txt
  grep -h "^not ok" out/ctest-$v.txt | sort > out/notok-$v.txt || true; head -60 out/notok-$v.txt
  f=; [ $v = tags ] && f=import; [ $v = time ] && f=due
  for t in import due tag export unicode edit hooks.on-add hooks.on-modify; do
    echo "--- $t.test.py: $( (cd build/test && python3 $t.test.py 2>&1) > out/one.txt; grep -c '^ok' out/one.txt || true) ok, $(grep -c '^not ok' out/one.txt || true) not ok, $(grep -ci '# skip' out/one.txt || true) skipped"
    [ "$t" = "$f" ] && cat out/one.txt || true
  done
done
echo "=== compare"
for v in tags time; do echo "failures on $v that develop does not have:"; comm -13 out/notok-develop.txt out/notok-$v.txt | head -40; done
python3 ci/compare.py "$PWD/out/task-develop$exe" "$PWD/out/task-tags$exe" "$PWD/out/task-time$exe" "$PWD/doc/rc"
