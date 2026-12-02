#!/bin/bash
# Термінал "на" PC2/PC3: ./pc_shell.sh pc2
NS=${1:?вкажіть pc2 або pc3}
exec sudo ip netns exec "$NS" unshare --uts sh -c "hostname $NS; cd '$HOME'; exec sudo -u '$USER' bash -i"
