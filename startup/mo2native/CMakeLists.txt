# Local source build. No installation, deployment, or access to a running MO2.
cmake_minimum_required(VERSION 3.23)
project(MO2StartupExperiment LANGUAGES CXX RC)
if(NOT MSVC OR NOT CMAKE_SIZEOF_VOID_P EQUAL 8)
    message(FATAL_ERROR "Requires a 64-bit MSVC toolchain")
endif()
foreach(arg SUPER DEPS IMPORTS USVFS DDS_ROOT ZROOT)
    if(NOT IS_DIRECTORY "${${arg}}")
        message(FATAL_ERROR "Missing ${arg}")
    endif()
endforeach()
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY MultiThreadedDLL)
set(CMAKE_AUTOGEN_PARALLEL 4)
set(CMAKE_SKIP_INSTALL_RULES ON)
set(CMAKE_INCLUDE_CURRENT_DIR ON)
find_package(Qt6 6.7.1 EXACT REQUIRED COMPONENTS
    Core Network Widgets QuickWidgets WebEngineWidgets WebSockets)

# Use the source sets and filters from the 2.5.2 distribution. Translation,
# deployment, and packaging are intentionally left to the original build.
function(mo2_configure_library target)
    file(GLOB_RECURSE sources CONFIGURE_DEPENDS
        "*.cpp" "*.h" "*.ui" "*.qrc" "*.rc")
    target_sources(${target} PRIVATE ${sources})
    target_include_directories(${target} PUBLIC
        "${CMAKE_CURRENT_SOURCE_DIR}" "${DEPS}/boost")
    target_compile_definitions(${target} PRIVATE
        _UNICODE UNICODE NOMINMAX _CRT_SECURE_NO_WARNINGS
        BOOST_CONFIG_SUPPRESS_OUTDATED_MESSAGE
        _SILENCE_CXX17_CODECVT_HEADER_DEPRECATION_WARNING
        QT_MESSAGELOGCONTEXT GITID="${BUILD_LABEL}")
    target_compile_options(${target} PRIVATE
        "$<$<COMPILE_LANGUAGE:CXX>:/bigobj;/utf-8;/FS>")
    if(NOT target STREQUAL "bsatk")
        target_compile_options(${target} PRIVATE "$<$<COMPILE_LANGUAGE:CXX>:/permissive->")
    endif()
    if(target STREQUAL "organizer" OR target STREQUAL "githubpp")
        set_target_properties(${target} PROPERTIES AUTOMOC ON AUTOUIC ON AUTORCC ON)
    endif()
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/pch.h")
        target_precompile_headers(${target} PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/pch.h")
    endif()
    target_link_libraries(${target} PRIVATE Version Dbghelp)
endfunction()
function(mo2_configure_executable target)
    mo2_configure_library(${target})
    set_target_properties(${target} PROPERTIES WIN32_EXECUTABLE TRUE)
endfunction()
function(mo2_add_filter)
endfunction()
function(mo2_deploy_qt)
endfunction()
function(mo2_install_target)
endfunction()
set(MO2_SUPER_PATH "${SUPER}")
set(MO2_UIBASE_PATH "${SUPER}/uibase")
foreach(part githubpp esptk bsatk)
    add_subdirectory("${SUPER}/${part}/src" "${part}")
endforeach()
if(NOT DEFINED ORGANIZER_SOURCE)
    set(ORGANIZER_SOURCE "${SUPER}/modorganizer/src")
endif()
add_subdirectory("${ORGANIZER_SOURCE}" modorganizer)
target_link_libraries(githubpp PRIVATE Qt6::Core Qt6::Network)
target_include_directories(bsatk PUBLIC "${DDS_ROOT}" PRIVATE
    "${ZROOT}/include" "${DEPS}/lz4/lib")
target_link_libraries(bsatk PRIVATE "${ZROOT}/lib/zlib.lib" "${DEPS}/lz4/bin/liblz4.lib")
target_include_directories(organizer PRIVATE
    "${SUPER}/uibase/src" "${SUPER}/uibase/src/game_features"
    "${SUPER}/archive/src" "${SUPER}/lootcli/include"
    "${USVFS}/include/usvfs" "${DEPS}/bsarch")
target_link_directories(organizer PRIVATE "${DEPS}/boost/lib64-msvc-14.3/lib")
target_link_libraries(organizer PRIVATE
    githubpp esptk bsatk
    "${IMPORTS}/uibase.lib" "${IMPORTS}/archive.lib" "${IMPORTS}/usvfs_x64.lib"
    "${DEPS}/bsarch/libbsarch_OOP.lib" "${DEPS}/bsarch/libbsarch.lib"
    Qt6::Network Qt6::Widgets Qt6::QuickWidgets Qt6::WebEngineWidgets Qt6::WebSockets
    libboost_thread-vc143-mt-x64-1_85.lib libboost_program_options-vc143-mt-x64-1_85.lib)
target_link_options(organizer PRIVATE /LTCG /INCREMENTAL:NO /OPT:REF /OPT:ICF)
