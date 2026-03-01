import langchain
print(f"Langchain version: {langchain.__version__}")
try:
    from langchain.agents import AgentType
    print("Found in langchain.agents")
except ImportError as e:
    print(f"Not found in langchain.agents: {e}")

try:
    from langchain.agents.agent_types import AgentType
    print("Found in langchain.agents.agent_types")
except ImportError as e:
    print(f"Not found in langchain.agents.agent_types: {e}")
