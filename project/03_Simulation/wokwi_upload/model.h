#pragma once
#include <cstdarg>
namespace Eloquent {
    namespace ML {
        namespace Port {
            class RandomForest {
                public:
                    /**
                    * Predict class for features vector
                    */
                    int predict(float *x, uint8_t *votes_out = nullptr) {
                        uint8_t votes[4] = { 0 };
                        // tree #1
                        if (x[4] <= 31.921875) {
                            if (x[7] <= 0.01953125) {
                                votes[0] += 1;
                            }

                            else {
                                votes[0] += 1;
                            }
                        }

                        else {
                            if (x[0] <= 0.02734375) {
                                if (x[5] <= 11.55859375) {
                                    if (x[2] <= 3.91796875) {
                                        if (x[6] <= 26.04296875) {
                                            if (x[3] <= 0.00390625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[5] <= 6.5390625) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[2] <= 5.53125) {
                                            if (x[5] <= 7.56640625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= -0.01171875) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[6] <= 52.140625) {
                                        if (x[5] <= 21.44921875) {
                                            if (x[5] <= 17.8984375) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[3] <= 0.00390625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[2] <= 0.69921875) {
                                            if (x[4] <= 34.9609375) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[3] <= 0.046875) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[1] <= -0.703125) {
                                    if (x[5] <= 25.1953125) {
                                        if (x[2] <= 0.89453125) {
                                            if (x[5] <= 24.1015625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[0] <= 24.28515625) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[3] <= 0.00390625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[0] <= 5.4765625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[5] <= 23.0) {
                                        if (x[0] <= 0.34765625) {
                                            if (x[0] <= 0.25390625) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[7] <= 0.3125) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[4] <= 34.89453125) {
                                            if (x[5] <= 29.84765625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[6] <= 37.64453125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // tree #2
                        if (x[3] <= 0.0) {
                            if (x[3] <= 0.0) {
                                if (x[0] <= 0.00390625) {
                                    votes[0] += 1;
                                }

                                else {
                                    votes[0] += 1;
                                }
                            }

                            else {
                                if (x[1] <= -0.03515625) {
                                    if (x[0] <= 0.0390625) {
                                        if (x[4] <= 24.03125) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[2] <= 0.56640625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        votes[0] += 1;
                                    }
                                }

                                else {
                                    if (x[0] <= 0.0625) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[0] <= 0.0625) {
                                            if (x[1] <= 0.00390625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[6] <= 15.05078125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        else {
                            if (x[0] <= 0.02734375) {
                                if (x[4] <= 33.171875) {
                                    if (x[4] <= 32.32421875) {
                                        if (x[0] <= 0.00390625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }

                                    else {
                                        if (x[3] <= 0.015625) {
                                            if (x[4] <= 32.4765625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }
                                }

                                else {
                                    if (x[0] <= 0.0078125) {
                                        if (x[6] <= 57.7890625) {
                                            if (x[2] <= 1.1640625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[3] <= 0.0078125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.015625) {
                                            if (x[1] <= -0.0078125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[7] <= 0.23046875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[5] <= 8.4609375) {
                                    if (x[1] <= -0.03515625) {
                                        if (x[4] <= 33.29296875) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[2] <= -0.3125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.09375) {
                                            if (x[2] <= 6.9765625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[4] <= 33.71484375) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[2] <= 5.01953125) {
                                        if (x[1] <= -1.0625) {
                                            if (x[4] <= 33.5859375) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[6] <= 42.90625) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[4] <= 34.578125) {
                                            if (x[6] <= 55.87109375) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[0] <= 0.125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // tree #3
                        if (x[5] <= 6.76171875) {
                            if (x[6] <= 52.80078125) {
                                votes[0] += 1;
                            }

                            else {
                                if (x[4] <= 33.31640625) {
                                    votes[0] += 1;
                                }

                                else {
                                    if (x[2] <= -0.01953125) {
                                        if (x[1] <= -0.26171875) {
                                            if (x[7] <= 0.20703125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= -0.0390625) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.046875) {
                                            if (x[5] <= 5.5390625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[4] <= 33.71875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        else {
                            if (x[6] <= 62.12890625) {
                                if (x[4] <= 32.8671875) {
                                    if (x[4] <= 31.80859375) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[0] <= 0.0625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[2] <= 2.08203125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[6] <= 43.109375) {
                                        if (x[5] <= 22.1015625) {
                                            if (x[5] <= 18.7109375) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[0] <= 0.2265625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[2] <= -0.03515625) {
                                            if (x[6] <= 58.76171875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[5] <= 18.26171875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[3] <= 0.0) {
                                    if (x[2] <= 2.875) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[2] <= 2.87890625) {
                                            votes[1] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }
                                }

                                else {
                                    if (x[3] <= 0.00390625) {
                                        if (x[7] <= 0.48046875) {
                                            if (x[2] <= 3.87890625) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[5] <= 15.83203125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[3] <= 0.046875) {
                                            if (x[1] <= 0.0078125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= 0.046875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // tree #4
                        if (x[0] <= 0.02734375) {
                            if (x[3] <= 0.00390625) {
                                if (x[3] <= 0.0) {
                                    if (x[3] <= 0.0) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        votes[0] += 1;
                                    }
                                }

                                else {
                                    if (x[5] <= 19.09375) {
                                        if (x[7] <= 0.01953125) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }

                                    else {
                                        if (x[5] <= 19.1171875) {
                                            votes[1] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[4] <= 32.16015625) {
                                    if (x[2] <= -32.9453125) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        votes[0] += 1;
                                    }
                                }

                                else {
                                    if (x[5] <= 8.0) {
                                        if (x[2] <= 3.60546875) {
                                            if (x[5] <= 6.52734375) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[4] <= 34.83203125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[4] <= 35.25390625) {
                                            if (x[1] <= -0.01953125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[6] <= 26.0859375) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        else {
                            if (x[2] <= 7.171875) {
                                if (x[5] <= 23.0234375) {
                                    if (x[3] <= 0.0) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[1] <= 0.40234375) {
                                            if (x[6] <= 63.46875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[3] <= 0.01171875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[2] <= 0.65234375) {
                                        if (x[5] <= 28.71484375) {
                                            if (x[5] <= 23.09765625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[5] <= 30.41015625) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.22265625) {
                                            if (x[0] <= 0.1171875) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= 1.01953125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                votes[0] += 1;
                            }
                        }

                        // tree #5
                        if (x[5] <= 6.78515625) {
                            if (x[4] <= 33.31640625) {
                                votes[0] += 1;
                            }

                            else {
                                if (x[4] <= 33.6953125) {
                                    if (x[3] <= 0.0078125) {
                                        if (x[2] <= -0.02734375) {
                                            if (x[2] <= -0.16796875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= -11.625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[6] <= 56.46875) {
                                            if (x[0] <= 0.0390625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= -0.03125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[4] <= 34.48828125) {
                                        if (x[0] <= 0.01953125) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[2] <= 0.46484375) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[1] <= -0.0078125) {
                                            if (x[2] <= 6.171875) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }
                                }
                            }
                        }

                        else {
                            if (x[3] <= 0.0) {
                                if (x[3] <= 0.0) {
                                    if (x[3] <= 0.0) {
                                        if (x[0] <= 0.00390625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }

                                    else {
                                        if (x[3] <= 0.0) {
                                            if (x[0] <= 0.03515625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= -0.03515625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[3] <= 0.0) {
                                        votes[2] += 1;
                                    }

                                    else {
                                        votes[0] += 1;
                                    }
                                }
                            }

                            else {
                                if (x[6] <= 62.12890625) {
                                    if (x[2] <= 6.05859375) {
                                        if (x[6] <= 49.5234375) {
                                            if (x[5] <= 16.3046875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[7] <= 0.51953125) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[6] <= 55.87890625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[7] <= 0.26953125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[0] <= 0.0234375) {
                                        if (x[4] <= 32.31640625) {
                                            if (x[4] <= 4.0) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[2] <= 5.59375) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[3] <= 0.03125) {
                                            if (x[4] <= 34.74609375) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= 0.0546875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // tree #6
                        if (x[3] <= 0.0) {
                            if (x[4] <= 33.72265625) {
                                votes[0] += 1;
                            }

                            else {
                                if (x[4] <= 34.0625) {
                                    if (x[0] <= 0.05859375) {
                                        if (x[0] <= 0.03515625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[6] <= 50.328125) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        votes[0] += 1;
                                    }
                                }

                                else {
                                    if (x[2] <= -0.1171875) {
                                        if (x[7] <= 0.5) {
                                            votes[1] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }

                                    else {
                                        if (x[5] <= 2.00390625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }
                                }
                            }
                        }

                        else {
                            if (x[5] <= 7.76171875) {
                                if (x[3] <= 0.03125) {
                                    if (x[6] <= 37.05859375) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[2] <= -0.0234375) {
                                            if (x[2] <= -0.17578125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[3] <= 0.00390625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[4] <= 33.609375) {
                                        if (x[3] <= 0.03125) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.390625) {
                                            if (x[7] <= 0.9375) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[6] <= 57.3203125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[4] <= 31.859375) {
                                    votes[0] += 1;
                                }

                                else {
                                    if (x[4] <= 34.109375) {
                                        if (x[0] <= 0.03125) {
                                            if (x[4] <= 33.7578125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[4] <= 32.9609375) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.0078125) {
                                            if (x[5] <= 7.796875) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[0] <= 0.0859375) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // tree #7
                        if (x[3] <= 0.0) {
                            if (x[4] <= 34.0625) {
                                if (x[1] <= -54.7734375) {
                                    votes[0] += 1;
                                }

                                else {
                                    votes[0] += 1;
                                }
                            }

                            else {
                                if (x[4] <= 35.109375) {
                                    if (x[7] <= 0.6875) {
                                        if (x[1] <= 0.0390625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[5] <= 21.5546875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[1] <= -0.01953125) {
                                            if (x[1] <= -0.01953125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= -0.01953125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    votes[0] += 1;
                                }
                            }
                        }

                        else {
                            if (x[5] <= 7.1328125) {
                                if (x[4] <= 33.29296875) {
                                    if (x[2] <= -17.62890625) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        votes[0] += 1;
                                    }
                                }

                                else {
                                    if (x[0] <= 0.0859375) {
                                        if (x[5] <= 0.0078125) {
                                            if (x[6] <= 55.203125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[5] <= 5.91015625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.09765625) {
                                            if (x[3] <= 0.01171875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[7] <= 0.35546875) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[1] <= -0.0234375) {
                                    if (x[5] <= 22.609375) {
                                        if (x[3] <= 0.00390625) {
                                            if (x[0] <= 0.05078125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[2] <= 3.09375) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[6] <= 41.05859375) {
                                            if (x[2] <= -0.203125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[2] <= 0.3046875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[0] <= 0.03125) {
                                        if (x[3] <= 0.01171875) {
                                            if (x[2] <= 3.640625) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[0] <= 0.0078125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[6] <= 45.5859375) {
                                            if (x[4] <= 32.51171875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }

                                        else {
                                            if (x[1] <= 0.109375) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        // tree #8
                        if (x[0] <= 0.03125) {
                            if (x[6] <= 11.26171875) {
                                if (x[2] <= -0.0) {
                                    if (x[2] <= -0.5234375) {
                                        if (x[0] <= 0.00390625) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }

                                    else {
                                        if (x[0] <= 0.0234375) {
                                            if (x[5] <= 24.80078125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }

                                        else {
                                            if (x[3] <= 0.0078125) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[2] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[2] <= 0.0390625) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[3] <= 0.01171875) {
                                            if (x[2] <= 0.8515625) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[2] <= 0.171875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[4] <= 32.671875) {
                                    if (x[5] <= 14.06640625) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[5] <= 14.06640625) {
                                            votes[3] += 1;
                                        }

                                        else {
                                            votes[0] += 1;
                                        }
                                    }
                                }

                                else {
                                    if (x[4] <= 35.25) {
                                        if (x[1] <= -0.00390625) {
                                            if (x[2] <= 6.171875) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[5] <= 7.9296875) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[5] <= 14.2890625) {
                                            if (x[2] <= 2.83203125) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[3] <= 0.0078125) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }
                        }

                        else {
                            if (x[3] <= 0.0) {
                                if (x[1] <= 0.0390625) {
                                    if (x[2] <= 0.75) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[4] <= 33.70703125) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[2] <= 0.76171875) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[4] <= 34.0625) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        if (x[5] <= 21.57421875) {
                                            votes[0] += 1;
                                        }

                                        else {
                                            if (x[4] <= 35.11328125) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }
                                    }
                                }
                            }

                            else {
                                if (x[6] <= 74.4609375) {
                                    if (x[6] <= 48.7734375) {
                                        if (x[4] <= 32.8515625) {
                                            if (x[2] <= -17.62890625) {
                                                votes[0] += 1;
                                            }

                                            else {
                                                votes[0] += 1;
                                            }
                                        }

                                        else {
                                            if (x[2] <= 0.8828125) {
                                                votes[1] += 1;
                                            }

                                            else {
                                                votes[3] += 1;
                                            }
                                        }
                                    }

                                    else {
                                        if (x[3] <= 0.01171875) {
                                            if (x[5] <= 8.30859375) {
                                                votes[2] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }

                                        else {
                                            if (x[5] <= 8.84375) {
                                                votes[3] += 1;
                                            }

                                            else {
                                                votes[1] += 1;
                                            }
                                        }
                                    }
                                }

                                else {
                                    if (x[6] <= 74.46484375) {
                                        votes[0] += 1;
                                    }

                                    else {
                                        votes[0] += 1;
                                    }
                                }
                            }
                        }

                        // return argmax of votes
                        uint8_t classIdx = 0;
                        float maxVotes = votes[0];

                        for (uint8_t i = 1; i < 4; i++) {
                            if (votes[i] > maxVotes) {
                                classIdx = i;
                                maxVotes = votes[i];
                            }
                        }

                        if (votes_out) { for (uint8_t i = 0; i < 4; i++) votes_out[i] = votes[i]; }
                        return classIdx;
                    }

                protected:
                };
            }
        }
    }
// Decision thresholds calibrated by ia/make_edge_artifacts.py.
// ALERT_VOTES: trees (of 8) that must vote abnormal for a local alert.
// ESCALATE_VOTES: abnormal votes from which the window goes to the Fog model.
#define EDGE_ALERT_VOTES 8
#define EDGE_ESCALATE_VOTES 4
