//
// Created by Fido on 2024-12-30.
//

#pragma once

#include <filesystem>

#include "future-config/future-config_export.h"

namespace fs = std::filesystem;

fs::path FUTURE_CONFIG_EXPORT get_running_executable_path();

fs::path FUTURE_CONFIG_EXPORT get_resource_path(const fs::path& relative_path);


