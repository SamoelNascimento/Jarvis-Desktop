# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
from ultron.robot_face import RobotMotion,FacePose,RobotFace

def test_robot_blinks_and_returns_to_open_eyes():
    motion=RobotMotion()
    pose,_=motion.step(0,'idle');assert pose.openness==1
    motion.step(3.71,'idle')
    pose,delay=motion.step(3.82,'idle');assert pose.openness<.2 and delay<=30
    pose,_=motion.step(3.96,'idle');assert pose.openness==1

def test_robot_gaze_is_smoothed_and_bounded():
    motion=RobotMotion()
    for i in range(40):pose,_=motion.step(i*.08,'idle',(50,-50))
    assert .9<pose.x<=1 and -1<=pose.y<-.9

def test_disabled_animations_leave_eyes_still():
    motion=RobotMotion()
    for t in [0,3.8,8,20]:
        pose,delay=motion.step(t,'thinking',(1,1),motion=False)
        assert pose==FacePose(0,0,1) and delay==400
    pose,_=motion.step(21,'idle',listening=False)
    assert pose.openness==.5

def test_greets_once_when_pointer_enters_and_can_still_look():
    motion=RobotMotion()
    motion.step(0,'idle')
    for tick in range(1,8):
        p,delay=motion.step(tick*.03,'idle',(1,0),hover=True)
    assert p.joy>.85 and p.x>.8 and delay<=30
    for tick in range(8,42):
        p,_=motion.step(tick*.03,'idle',(-1,0),hover=True)
    assert p.joy<.1 and p.x<-.9

def test_face_is_fitted_and_has_distinct_expressions():
    from ultron.robot_face import render_face
    images=[render_face(80,50,pose,on) for pose,on in [
        (FacePose(),True),(FacePose(joy=1),True),(FacePose(talk=.9),True),(FacePose(),False)]]
    assert all(im.width<=80 and im.height<=50 for im in images)
    assert len({im.tobytes() for im in images})==4
    assert all(im.getpixel((0,0))[3]==0 for im in images)
