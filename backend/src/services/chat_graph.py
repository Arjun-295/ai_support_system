from typing import Annotated, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AnyMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages


class ChatState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def build_chat_graph(chat_model: BaseChatModel):
    def generate_reply(state: ChatState) -> dict[str, list[AnyMessage]]:
        return {"messages": [chat_model.invoke(state["messages"])]}

    graph = StateGraph(ChatState)
    graph.add_node("generate_reply", generate_reply)
    graph.add_edge(START, "generate_reply")
    graph.add_edge("generate_reply", END)
    return graph.compile()
