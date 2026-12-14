#!/usr/bin/env bash
# Gets JDK 8 and Maven 3.9.9 into work/tools, then builds ChaosAPI and FlakeSync at fixed commits.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p work/tools
cd work

case "$(uname -s)" in
  Darwin) os=mac; arch=x64; home=tools/jdk8/Contents/Home ;;
  *) os=linux; home=tools/jdk8
     case "$(uname -m)" in aarch64|arm64) arch=aarch64 ;; *) arch=x64 ;; esac ;;
esac

if [ ! -d tools/jdk8 ]; then
  mkdir tools/jdk8
  curl -fsSL "https://api.adoptium.net/v3/binary/latest/8/ga/$os/$arch/jdk/hotspot/normal/eclipse" | tar xz -C tools/jdk8 --strip-components 1
fi
if [ ! -d tools/apache-maven-3.9.9 ]; then
  curl -fsSL https://archive.apache.org/dist/maven/maven-3/3.9.9/binaries/apache-maven-3.9.9-bin.tar.gz | tar xz -C tools
fi
export JAVA_HOME="$PWD/$home"
export PATH="$PWD/tools/apache-maven-3.9.9/bin:$JAVA_HOME/bin:$PATH"

get() {
  [ -d "$2" ] || git clone -q "https://github.com/$1" "$2"
  git -C "$2" checkout -q "$3"
}
get Yhcrown/ChaosAPI ChaosAPI 1b829abcf076471e3d52db3e0856b91622109394
get UT-SE-Research/FlakeSync FlakeSync aa726a56c4c42f5b267bb448f3a9355f81ad79fa
(cd ChaosAPI && mvn -q -B -DskipTests package)
(cd FlakeSync && mvn -q -B install -DskipTests)
echo "Tools built. Next step: python3 detect.py"
