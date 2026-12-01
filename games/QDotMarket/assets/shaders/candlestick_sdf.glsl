#version 330 core
float sdCandle(vec2 p, vec2 b){ vec2 d = abs(p)-b; return length(max(d,0.0)); }
