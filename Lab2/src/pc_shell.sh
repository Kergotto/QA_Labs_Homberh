#!/bin/bash
# Термінал "на" PC1 або PC2: ./pc_shell.sh pc1
NS=${1:?вкажіть pc1 або pc2}
DIR=$(cd "$(dirname "$0")" && pwd)
exec sudo ip netns exec "$NS" sudo -u "$USER" env PC_NAME="${NS^^}" bash --rcfile "$DIR/pcrc" -i
