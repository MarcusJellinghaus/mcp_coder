"""Foundation configuration data for MCP Coder.

Responsibility:
    Config data the rest of the application builds on: label definitions
    (`labels.json`), workflow mapping, the MLflow config type, TOML helpers.
    No internal dependencies.

Not here:
    - reading the user config file → `utils.user_config`
    - loading the MLflow config → `utils.mlflow_config_loader`
"""

from .mlflow_config import MLflowConfig

__all__ = [
    "MLflowConfig",
]
