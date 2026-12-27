// windows.h 를 끌어오고 우리 이름과 겹치는 매크로를 푼다(다른 플랫폼에서는 빈 머리다)
#pragma once
#ifdef _WIN32
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  ifndef NOMINMAX
#    define NOMINMAX
#  endif
#  include <windows.h>
#  undef BOOL
#  undef ERROR
#  undef OPAQUE     // SetKind::OPAQUE
#  undef STRICT     // PidRefPolicy::STRICT
#  undef near       // 지역 변수 · 함수 이름
#  undef far
#endif
