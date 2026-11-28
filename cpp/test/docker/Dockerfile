# Image for running the platform tests on Linux (see ../run_tests.cmake). One image is built for each tested compiler:
# the base image and the packages with the compiler are set by the build arguments.

ARG BASE_IMAGE
FROM ${BASE_IMAGE}

# packages with the compiler (empty if the compiler is a part of the base image)
ARG COMPILER_PACKAGES=""
ARG CMAKE_VERSION=4.2.3
# vcpkg commit: determines the versions of the dependencies
ARG VCPKG_COMMIT=99541cc939bf01ae3c42f928266d648f5acb88fd

ENV DEBIAN_FRONTEND=noninteractive

# build tools and vcpkg prerequisites
RUN apt-get update \
	&& apt-get install -y --no-install-recommends \
		ca-certificates curl git make ninja-build pkg-config tar unzip zip \
		${COMPILER_PACKAGES} \
	&& rm -rf /var/lib/apt/lists/*

# CMake: the version required by the project is newer than the one in the older distributions
RUN curl -fsSL "https://github.com/Kitware/CMake/releases/download/v${CMAKE_VERSION}/cmake-${CMAKE_VERSION}-linux-x86_64.tar.gz" \
	| tar -xz --strip-components=1 -C /usr/local

# vcpkg
ENV VCPKG_ROOT=/opt/vcpkg
ENV VCPKG_DISABLE_METRICS=1
RUN git init -q ${VCPKG_ROOT} \
	&& cd ${VCPKG_ROOT} \
	&& git fetch -q --depth 1 https://github.com/microsoft/vcpkg.git ${VCPKG_COMMIT} \
	&& git checkout -q FETCH_HEAD \
	&& ./bootstrap-vcpkg.sh

# The dependencies are built here, so that the tests restore them from the vcpkg binary cache instead of building them.
# The list has to be the same as in ../cmake/PlatformTestCommon.cmake.
RUN ${VCPKG_ROOT}/vcpkg install fkyaml inja spdlog tclap fmt --triplet=x64-linux \
	&& rm -rf ${VCPKG_ROOT}/buildtrees ${VCPKG_ROOT}/packages ${VCPKG_ROOT}/downloads

WORKDIR /work
