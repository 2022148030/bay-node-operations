# Source this file from the project directory in WSL Ubuntu.
taskProjectRoot="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$taskProjectRoot/tools/linux/bin:$PATH"
export KUBECONFIG="$taskProjectRoot/.local/kube/config"
mkdir -p "$taskProjectRoot/.local/kube"
printf '%s\n' 'BAY Linux tools activated for this shell.'
