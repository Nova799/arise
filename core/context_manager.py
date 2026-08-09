import logging
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

logger = logging.getLogger(__name__)


def summarize_old_history(old_messages: list, rescue_model) -> SystemMessage:
    """Résume les anciens échanges pour libérer des tokens."""
    prompt = "Résume de manière très concise (3 phrases max) les faits et décisions clés de cette conversation :\n\n"
    for m in old_messages:
        prompt += f"{m.type}: {m.content}\n"

    summary_response = rescue_model.invoke(prompt)
    return SystemMessage(content=f"📌 RÉSUMÉ DU CONTEXTE PRÉCÉDENT : {summary_response.content}")


def prepare_context_window(
    system_prompt: SystemMessage,
    raw_history: list,
    rescue_model=None,
    max_history_turns: int = 6,
    summary_threshold: int = 10
) -> list:
    """
    Construit la fenêtre de contexte optimale :
    [SystemMessage Prompt] + [Résumé éventuel] + [6 derniers messages]
    """
    # 1. Isolation des messages conversationnels (Human/AI)
    clean_history = [msg for msg in raw_history if not isinstance(
        msg, (SystemMessage, ToolMessage))]

    # 2. Déclenchement du résumé si le seuil est dépassé
    if len(clean_history) > summary_threshold and rescue_model is not None:
        try:
            old_messages = clean_history[:-max_history_turns]
            recent_messages = clean_history[-max_history_turns:]

            summary_msg = summarize_old_history(old_messages, rescue_model)
            return [system_prompt, summary_msg] + recent_messages
        except Exception as e:
            logger.warning(
                f"Échec du résumé d'historique, fallback sur fenêtre glissante : {e}")

    # 3. Fenêtre glissante standard si < seuil ou en cas d'erreur
    recent_history = clean_history[-max_history_turns:]
    return [system_prompt] + recent_history


def prune_tool_messages_for_storage(messages: list) -> list:
    """
    Purge les ToolMessage et supprime les tool_calls orphelins des AIMessage
    pour éviter les erreurs de structure ChatHistory dans LangGraph.
    """
    filtered = []
    for msg in messages:
        if isinstance(msg, (SystemMessage, ToolMessage)):
            continue

        if isinstance(msg, AIMessage):
            # Réinitialisation de tool_calls pour ne pas bloquer les futurs tours
            clean_ai_msg = AIMessage(content=msg.content, tool_calls=[])
            filtered.append(clean_ai_msg)
        elif isinstance(msg, HumanMessage):
            filtered.append(msg)

    return filtered
