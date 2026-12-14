### User story: A user storyLinks to an external site. describing who your target user is and why they’re using the application. For example, a statement: "As a [type of user], I want [a goal] so that [a benefit]."

Angel (one of the team members) is a music producer, and he wanted to tackle a challenge a producer faces constantly. Playback is an application that is intended to be used by amateur reggaeton and trap music producers. When an artist listens to beats producers send them, they usually do it on their phone, car, or earbuds; not professional production headphones. The problem is that the beat will sound very different depending on the device the artist listens on. For example, phones have trouble with playing the low frequencies of the bass, headphones cause hi-hats and snares to sound loud and annoying, and cars usually boost the low ends of the beat so it sounds boomy. This is a problem because producers often have issues having their beat sound good on every device. Because of this, we built a tool that finds where the beat does not sound good on those devices and fixes them before being sent to the artist. After these fixes, the producer can send the artist a version of the beat that sounds good no matter the device they listen on.

### Design: How the agent works. How does it connect (READ/WRITE) to its data and environment? If there are multiple agents, how do they interact? A diagram is welcome.

There are three agents (one for each device we wanted to analyze) that run in parallel: phone, car, and earbuds. Each one of these simulates how the beat sounds on its device and python scripts use math to understand how the beat sounds. This code determines if a beat will either pass or fail on a certain device and the LLM explains why it will or won't pass. There is a fixer agent that writes the audio code and runs it in a sandbox. It uses numpy and scipy to fix the changes needed for it to pass the device test. After this, the devices are tested again and a guardrail checks if any change ruined the beat. If a part still fails, it goes back to the LLM and it tries to fix it for a maximum of 4 rounds. After this, the producer listens to the new version (emulating human in the loop) and approves and downloads it or rejects it with a note to the LLM.

As for the data, the system uses an uploaded WAV file and we use Gemini 3.5 flash for the model. And at the end it writes a version of the beat that is fixed as a new WAV and a small report of what it did to guide the producer.

### Evaluation: How you show the agent delivers on the user story. Describe how you would source example tests and judge the behavior of the agent (creating the actual eval dataset and evals is optional).

To evaluate the agent we tested it on 3 real beats and purposely broke them (no 808 on the phone, loud hi hats, and boomy bass) so that we knew which device it would fail on. In total, we had 6 different versions for each beat (one clean, one for each flaw and two that mix flaws together) so in total we had 18 cases that we analyzed 3 times each (54 in total). Out of those 18 cases, 16 of them passed on every run and 2 failed on every run. The phone check missed the bass flaw on one of the beats but every flaw that it did catch it got fixed.

### Token cost: Include an estimate of how much the agent costs to run per-task.

Each beat only costs around $0.04 on average. If the beat needs fixing it costs around $0.06 and has a maximum cost of $0.11. If the beat does not need fixing then it costs nothing since the measurements run in the code.

### Metrics: If you were to scale this up to many users, what would you track?

We would track if producers liked the fix or if they asked for another try. In relation to this, we would also track how long a fix takes and the cost per beat. If we have that there are a lot of rejections for one device then that means we would need to check how we are writing the fixes.

### Risks: What you were least sure would work, and how it turned out.

We were not really sure that the LLM could even write audio code that actually fixed the beat without making it sound really loud. Fortunately it did, it mostly fixed the beats in the first round and they sounded good.