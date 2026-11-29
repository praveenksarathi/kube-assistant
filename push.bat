@echo off
cd /d "H:\study\kiro study\agentic-kubernetes\kube-assistant"
git add -A
git commit -m "fix: always route deployment_execution to manifest_generator; remove NamedVector import; fix validator passed logic"
git push origin main
