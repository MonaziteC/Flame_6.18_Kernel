package org.flame.r16.pair;
class MatchTest {
    public static void main(String[] args){
        for(String s:new String[]{"frj","fjr","jrf","jfr","rfj","rjf"}){
            Match m=new Match();
            for(int i=0;i<3;i++){
                switch(s.charAt(i)){
                    case 'f':m.frame(5);break;
                    case 'r':m.result(5);break;
                    case 'j':m.jpeg(5);break;
                }
                if(m.matched()!=(i==2))throw new AssertionError(s);
            }
        }
        Match m=new Match();m.frame(4);m.jpeg(5);m.result(5);
        if(m.matched())throw new AssertionError();
        try{m.frame(4);throw new AssertionError();}catch(IllegalStateException ok){}
        m=new Match();m.jpeg(5);m.result(4);
        try{m.matched();throw new AssertionError();}catch(IllegalStateException ok){}
        System.out.println("6 orders and 3 rejection cases passed");
    }
}
