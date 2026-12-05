# Research and prior art

Reviewed 6 December 2026. Shortcut Check is a controlled experiment and a
regression check for one failure mode in image classification. Give the same
foreground two backgrounds and see if the same classifier changes its answer.
The question is useful when the task label should be invariant to the scene
behind the object.

## Community observations

- A TensorFlow user training on photos of printed pages reported successful
  classification on the original surface and poor results on a different table
  or when holding the pages. Their later comparison also changed training
  volume, so the reported improvement is exploratory. [Original discussion](https://www.reddit.com/r/tensorflow/comments/vf10t6/image_classification_problem/)
- A computer vision practitioner reported high benchmark performance followed
  by failure when an object appeared in a new setting. They used context slices
  and reviewed individual errors. [Practitioner discussion](https://www.reddit.com/r/computervision/comments/1ptm7wh/what_are_the_biggest_hidden_failure_modes_in/)
- Another builder trained a binary CNN with gray or noise backgrounds and
  reported that it performed near chance on real backgrounds. This makes a
  separate camera or background holdout the next evidence milestone.
  [Synthetic background discussion](https://www.reddit.com/r/computervision/comments/y4lno4/cnn_feature_learning_process/)

## Research that informed the experiment

| Source | Design implication |
| --- | --- |
| Geirhos et al., *Shortcut Learning in Deep Neural Networks* | Train and test scores depend on the conditions that made the shortcut predictive. Test conditions that break the correlation. [Nature Machine Intelligence](https://www.nature.com/articles/s42256-020-00257-z) |
| Xiao et al., *Noise or Signal*, ICLR 2021 | Compare paired conditions that control compositing. Their PyTorch ResNet-50 reached 86.2% on same-class replacement backgrounds and 78.9% on random replacement backgrounds on ImageNet-9. Those are their measurements. [Paper](https://arxiv.org/abs/2006.09994) · [Evaluation repository](https://github.com/MadryLab/backgrounds_challenge#test-accuracy-results-on-imagenet-9) |
| Sagawa et al., *Distributionally Robust Neural Networks for Group Shifts*, ICLR 2020 | Average accuracy can understate failures for minority groups. Assess observed background conditions separately; a third-background pilot is the next step for this repository. [Paper](https://arxiv.org/abs/1911.08731) |
| Hinns and Martens, *Counterfactual Frequency Tables* | Aggregate outcomes across cases and retain the specific failed inputs, so a striking example does not stand in for a dataset. Their method analyzes semantically labeled image segments. [Preprint](https://arxiv.org/abs/2405.15661) |
| Dwarakanath et al., *Identifying Implementation Bugs in Machine Learning based Image Classifiers using Metamorphic Testing* | A change that should preserve a task label can be made into a repeatable test. [Paper](https://arxiv.org/abs/1808.05353) |

## Existing software

| Project | Overlap and decision |
| --- | --- |
| Bag or Background? | The closest example already demonstrates background shortcuts, mitigation, and single-image browser inference for plastic bag versus jellyfish. Its offline benchmark swaps backgrounds and exports aggregate metrics. Shortcut Check puts paired predictions and exact failure IDs in the same browser workflow and supplies a CLI that checks user-supplied predictions against two regression thresholds. [GitHub repository](https://github.com/NamrataDatta04/jellyfish-image-classification) · [Offline evaluation](https://github.com/NamrataDatta04/jellyfish-image-classification/blob/main/robustness.py) |
| Google PAIR Saliency explorable | Two cat/dog models reveal a watermark shortcut through interactive examples and saliency. The comparable interaction makes the failure legible. Shortcut Check uses controlled image pairs and records exact failed case IDs. [Explorable](https://pair.withgoogle.com/explorables/saliency/) |
| FiftyOne | Offers aggregate and sample-level model evaluation and interactive debugging. Useful for broader vision teams. This repository's CLI accepts four CSV columns and returns a threshold failure status independently of the model framework. [Evaluation documentation](https://docs.voxel51.com/user_guide/evaluation.html) |

## Patent publications reviewed

These are technical comparisons of published descriptions.

| Publication | Published approach and relevance |
| --- | --- |
| DE102021104672A1, Robert Bosch GmbH | Encodes images into a latent representation and uses a trained generator to produce an image classified into a specified target class. It explicitly discusses irrelevant backgrounds in product inspection. This repository uses fixed foreground sprites and manually specified background conditions. [Publication](https://patents.google.com/patent/DE102021104672A1/en) |
| US20220004824A1 | Uses an optimization sequence to alter an image until a classifier assigns a target class and discusses using reviewed counterfactuals to retrain. This experiment assigns the intervention up front and records the classifier's observed response. [Publication](https://patents.google.com/patent/US20220004824A1/en) |
| US12400434B2, Tata Consultancy Services | Uses attribution scores over learned autoencoder embeddings to identify bias and generate counterfactual training images. In this project, training background assignments are known and set directly. [Publication](https://patents.google.com/patent/US12400434B2/en) |

## Decisions from this review

- **Keep the claim small.** The intervention holds the foreground constant in
  a synthetic example. It shows sensitivity under the two tested conditions.
  Each holdout pair uses a foreground variant absent from training.
- **Keep both accuracy and stability.** A model can be consistently wrong or
  can improve after a swap. The CLI reports original and swapped accuracy, flip
  rate, and the count of correct-to-wrong changes. Threshold both swapped
  accuracy and flip rate when using it as a release check.
- **Test the distinction that matters next.** Collect a separate physical
  capture session with unseen objects and a different surface, freeze that set
  before training, and disclose per-background denominators. Treat this as the
  next validation milestone after the synthetic experiment.
- **Competition context.** GFG describes a 90-minute live workshop and a
  separate month-long prize contest. The public page does not specify whether a
  published prototype can be reused in a prize entry. This repo records the
  pre-existing prototype and its evidence. [GFG programme and FAQ](https://www.geeksforgeeks.org/build-with-codex)
