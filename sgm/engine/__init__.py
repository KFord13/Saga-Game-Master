"""The turn loop. The engine decides what happens; the LLM only describes it.

    player text -> read it as ONE action (director model, JSON)
                -> check it against the scene, inventory and quests (engine)
                -> resolve with dice and update the state (engine)
                -> narrate the binding result (narrator model), then audit the narration
                -> save (engine)

Anything the player attempts that the game state does not support is refused by the engine
before the narrator is ever asked to write a word. That is what stops invented events."""
from .base import *  # noqa: F401,F403
from .prompts import *  # noqa: F401,F403
from .progression import *  # noqa: F401,F403
from .combat import *  # noqa: F401,F403
from .social import *  # noqa: F401,F403
from .advisors import *  # noqa: F401,F403
from .world_sim import *  # noqa: F401,F403
from .actions import *  # noqa: F401,F403
from .narration import *  # noqa: F401,F403
from .turn import *  # noqa: F401,F403
