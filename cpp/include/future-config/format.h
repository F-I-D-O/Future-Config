//
// Created by Fido on 2024-10-16.
//

// This is needed because GCC incorrectly reports C++20 support

#pragma once

#if __has_include(<format>)
	#include <format> // IWYU pragma: export
	namespace format = std;
#else
	// fmt/core.h does not provide fmt::format since fmt 11
	#include <fmt/format.h> // IWYU pragma: export
	namespace format = fmt;
#endif