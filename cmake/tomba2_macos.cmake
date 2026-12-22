if(APPLE)
    find_package(Python3 3.11 REQUIRED COMPONENTS Interpreter)
endif()

function(tomba2_runtime_config output target source dispatch)
    set(${output} "${source}" PARENT_SCOPE)
    if(NOT APPLE)
        return()
    endif()

    set(_config "${CMAKE_CURRENT_BINARY_DIR}/${target}-macos.toml")
    # Dispatch is an externally generated source. Read it after the framework's
    # source guard, not through a file dependency on its GENERATED placeholder.
    add_custom_target(${target}_macos_config
        COMMAND "${Python3_EXECUTABLE}"
            "${CMAKE_CURRENT_SOURCE_DIR}/tools/macos_runtime_config.py"
            --source "${CMAKE_CURRENT_SOURCE_DIR}/${source}"
            --output "${_config}"
            --framework "${PSXRECOMP_ROOT}"
            --dispatch "${dispatch}"
            --compiler "${CMAKE_C_COMPILER}"
        BYPRODUCTS "${_config}"
        DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/${source}"
            "${CMAKE_CURRENT_SOURCE_DIR}/tools/macos_runtime_config.py"
        COMMENT "Preparing native macOS overlay compilation for ${target}"
        VERBATIM)
    set(${output} "${_config}" PARENT_SCOPE)
endfunction()
