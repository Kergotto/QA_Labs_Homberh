#!/bin/bash
# Термінал "на" PC2 або RTR: ./pc_shell.sh pc2
NS=${1:?вкажіть pc2 або rtr}
exec sudo ip netns exec "$NS" unshare --uts sh -c "hostname $NS; cd '$HOME'; exec sudo -u '$USER' bash -i"
