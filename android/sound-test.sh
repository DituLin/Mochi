#!/bin/zsh
set -eu
cd "${0:A:h}"
mkdir -p app/src/androidTest/assets
for sample in 'wake:你好小墨' 'room:鱼缸温度' 'noise:天气怎么样'; do
    /usr/bin/say -v Tingting -o app/src/androidTest/assets/${sample%%:*}.wav --data-format=LEI16@16000 "${sample#*:}"
done
