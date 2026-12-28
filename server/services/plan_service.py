from models.pydantic_models import Message, PlanArguments, PlanStep, Tool, ToolResult


def update_plan(arguments: PlanArguments) -> ToolResult:
    """Accept a new plan. The agent keeps it with the message that carries this result."""
    text = "The plan is saved. You will find it in the <live> block." if arguments.steps else "There is no plan now."
    return ToolResult(text=text, plan=arguments.steps)


def current_plan(messages: list[Message]) -> list[PlanStep]:
    """
    The plan the model is working on: the last one in the conversation.

    It is looked up and not stored anywhere else, so it is always the right
    one, also after a rewind or when an old chat is opened. A finished plan is
    left out, because repeating it would only cost tokens.
    """
    for message in reversed(messages):
        if message.plan is not None:
            finished = all(step.status == "done" for step in message.plan)
            return [] if finished else message.plan
    return []


update_plan_tool = Tool(
    name="update_plan",
    description=(
        "Write down the plan for a job with several steps, or change it. "
        "Always send the whole plan; it replaces the one before. An empty list removes it."
    ),
    arguments=PlanArguments,
    run=update_plan,
    permission=lambda arguments: "allow",
)
