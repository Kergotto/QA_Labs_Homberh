#!/bin/bash
# Видалення тестової мережі (veth-пара зникає разом із просторами імен)
for ns in pc1 pc2; do
    ip netns del "$ns" 2>/dev/null && echo "$ns видалено"
done
ip netns list
