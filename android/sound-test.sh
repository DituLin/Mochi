#!/bin/zsh
set -eu
cd "${0:A:h}"
mkdir -p app/src/androidTest/assets
for sample in 'wake:你好小墨' 'room:鱼缸温度' 'noise:天气怎么样'; do
    /usr/bin/say -v Tingting -o app/src/androidTest/assets/${sample%%:*}.wav --data-format=LEI16@16000 "${sample#*:}"
done
for sample in 'song:你好小墨播放 BINGO' 'negative:你好小墨不要播放音乐' 'double:小墨小墨' 'bingo:播放 BINGO' 'milk:小明刚才喝了一百一十毫升奶'; do
    /usr/bin/say -v Tingting -o app/src/androidTest/assets/${sample%%:*}.wav --data-format=LEI16@16000 "${sample#*:}"
done
/usr/bin/say -v Samantha -o app/src/androidTest/assets/english.wav --data-format=LEI16@16000 "Hey Mochi"
