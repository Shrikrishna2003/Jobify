"""Tool registry. Only tools whose `roles` include the caller's role are visible
to the model and executable, so a candidate can never reach a recruiter tool even
if the model asks for it."""
import logging

from .base import Tool, ToolContext, ToolError, ToolResult
from . import candidate, recruiter

logger = logging.getLogger(__name__)

ALL_TOOLS = {tool.name: tool for tool in (*candidate.TOOLS, *recruiter.TOOLS)}


def tools_for(role):
    return [tool for tool in ALL_TOOLS.values() if role in tool.roles]


def declarations_for(role):
    return [tool.declaration() for tool in tools_for(role)]


def execute(name, args, ctx):
    allowed = {tool.name: tool for tool in tools_for(ctx.role)}
    tool = allowed.get(name)
    if tool is None:
        return ToolResult({'error': f'Unknown tool: {name}'})
    if not isinstance(args, dict):
        args = {}
    try:
        return tool.func(ctx, args)
    except ToolError as error:
        return ToolResult({'error': str(error)})
    except Exception:
        logger.exception('AI tool %s failed', name)
        return ToolResult({'error': 'The tool failed. Tell the user something went wrong.'})
