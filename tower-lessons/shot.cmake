# Test only: added to a lesson's build from outside, so the lesson's own files stay clean.
cmake_language(DEFER CALL target_compile_options tower_adventure PRIVATE -include ${SHOT_HEADER} -Werror -Wno-error=unused-parameter)
