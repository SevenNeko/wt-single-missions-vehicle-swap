"""领域规则：玩家槽位、挂载命名、输出命名。不读文件、不依赖 vendor。"""

from .loadouts import common_token_prefix, file_tag, is_placeholder, short_label, tokens
from .naming import plan_names, safe_model, safe_tag
from .player_slot import PlayerSlot, find_player_slot, unit_group

__all__ = ["common_token_prefix", "file_tag", "is_placeholder", "short_label", "tokens",
           "plan_names", "safe_model", "safe_tag",
           "PlayerSlot", "find_player_slot", "unit_group"]
