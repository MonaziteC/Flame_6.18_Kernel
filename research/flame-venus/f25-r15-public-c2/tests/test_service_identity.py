#!/usr/bin/env python3
"""Exercise exact service token functions with real host process and negative tokens."""
import pathlib,subprocess as sp,sys
P=pathlib.Path(__file__).resolve().parents[1];out=pathlib.Path(sys.argv[1]);out.mkdir(exist_ok=False)
s=(P/'PublicService.cpp').read_text();i=s.index('std::string serviceStartToken()');j=s.index('std::string selfToken;',i)
functions=s[i:j]
test=r'''
#include <algorithm>
#include <cassert>
#include <string>
#include <string_view>
#include <fcntl.h>
#include <cerrno>
#include <unistd.h>
#include <iostream>
'''
test+=functions+r'''
int main() {
 const auto own=serviceStartToken();assert(!own.empty()&&own==serviceStartToken());
 const auto pid=std::to_string(getpid());assert(own.starts_with(pid+":"));
 std::string_view node;const auto ready="ready:video16:"+own;
 assert(readyDecisionNode(ready,own,node)&&node=="video16");
 assert(!readyDecisionNode("ready:video16:0:1",own,node));
 assert(!readyDecisionNode("ready:video16:"+pid+":1",own,node));
 assert(!readyDecisionNode("ready:video16:"+own+":1",own,node));
 assert(!readyDecisionNode("ready:video16:a:"+own,own,node));
 assert(!readyDecisionNode("ready:video16:",own,node));
 assert(!readyDecisionNode("ready:video16",own,node));
 assert(!readyDecisionNode(ready,"",node));
 std::cout<<"PASS real proc stat PID/start ticks, exact ready token, stale/extra fields rejected\n";
}
'''
p=out/'test.cpp';p.write_text(test)
sp.run(['g++','-std=c++20','-Wall','-Werror','-O2',str(p),'-o',str(out/'test')],check=True)
sp.run([out/'test'],check=True)
