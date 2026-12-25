"""support plugin — the only tools of the agent that answers the firm's customers: the functions its guide names.

lid_yuborish / lid_yangilash    the customer's lead card, and the word to the managers
operatorga_otkazish             a person from the firm is called into the conversation
mashina_qidirish                the cars in work and their prices, from the company's operations centre (read only)

The panel does the work (POST {PANEL_URL}/api/hermes/tga/tool, instagram/tga_lead.py there) and never tells the managers
the same thing twice. Whose card it is comes from the conversation's own key, not from the model, so one customer's
chat cannot reach another's."""

from . import tools


def register(ctx):
    for schema in tools.SCHEMAS:
        ctx.register_tool(name=schema["name"], toolset="support", schema=schema, handler=tools.handler(schema["name"]))
